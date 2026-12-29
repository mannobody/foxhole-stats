"""Preview the latest screenshots in one Discord channel."""

import argparse
import asyncio
import sys
import tomllib
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from getpass import getpass
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

import discord
from PIL import Image

from .__main__ import review, show_result
from .rendering.leaderboard import generate
from .integrations.discord import CHANNEL_ID, latest_images, latest_statistics_window, server_names
from .integrations.sheets import SavedSubmission, connect
from .integrations.warapi import War
from .journal import NeedsReview, recognize_journal


ATTACHMENT_CACHE = Path("data/discord-attachments")


def discord_client():
    intents = discord.Intents.none()
    intents.message_content = True
    return discord.Client(intents=intents)


async def text_channel(client):
    try:
        channel = await client.fetch_channel(CHANNEL_ID)
    except discord.Forbidden as exc:
        raise ValueError(
            f"Discord не дал боту {client.user} (ID {client.user.id}) "
            f"доступ к каналу {CHANNEL_ID}. Проверьте, что этот бот есть на сервере "
            f"и у него разрешено «Просматривать канал». Код Discord {exc.code}."
        ) from exc
    if not isinstance(channel, discord.TextChannel):
        raise ValueError("Укажите текстовый канал сервера")
    return channel


@asynccontextmanager
async def _discord_channel(token):
    async with discord_client() as client:
        await client.login(token if token is not None else getpass("Токен Discord-бота > ").strip())
        yield await text_channel(client)


def render_output(args, results, names):
    if results.keys() - names.keys():
        raise ValueError("Не удалось получить серверные имена всех игроков из Discord")
    if args.gui:
        return results, names
    folder = generate(args.generate, results, names, background=args.background)
    print(f"Рейтинги сохранены в {folder}")
    return 0


async def _download_images(latest, report):
    ATTACHMENT_CACHE.mkdir(parents=True, exist_ok=True)
    downloaded = []
    for index, (player, submission) in enumerate(latest.items(), 1):
        path = ATTACHMENT_CACHE / str(submission.attachment.id)
        try:
            if path.is_file():
                report(f"Из кэша [{index}/{len(latest)}] · сообщение {submission.message_id}")
            else:
                report(f"Скачивание [{index}/{len(latest)}] · сообщение {submission.message_id}")
                raw = await submission.attachment.read()
                with TemporaryDirectory(dir=ATTACHMENT_CACHE, prefix=".download-") as directory:
                    temporary_path = Path(directory) / path.name
                    temporary_path.write_bytes(raw)
                    temporary_path.replace(path)
        except (OSError, discord.HTTPException) as exc:
            report(f"{submission.message_id} — не удалось скачать снимок. {exc}",
                   file=sys.stderr)
            continue
        downloaded.append((player, submission, path))
    return downloaded


def _analyze_images(downloaded, names, args, report, inspect_image):
    results = {}
    submissions = []
    failed = False
    for index, (player, submission, path) in enumerate(downloaded, 1):
        name = names.get(player, "Имя на сервере недоступно")
        report(f"Анализ [{index}/{len(downloaded)}] {name} ({player}) — "
               f"сообщение {submission.message_id}, отправитель {submission.identity.sender_id}, "
               f"файл {submission.attachment.id}")
        try:
            raw = path.read_bytes()
            with Image.open(BytesIO(raw)) as image:
                if inspect_image is None:
                    result = recognize_journal(image)
                else:
                    result = inspect_image(image, name, submission.message_id)
        except (OSError, NeedsReview, Image.DecompressionBombError) as exc:
            report(f"{submission.message_id} — требуется проверка. {exc}", file=sys.stderr)
            failed = True
            continue
        if args.review and inspect_image is None:
            result = review(result)
        if inspect_image is None:
            failed |= show_result(result, False, args.scores)
        else:
            failed |= result.needs_review
        results[player] = result
        if args.sync_sheets:
            submissions.append(SavedSubmission(
                player, submission.identity.sender_id, submission.message_id,
                submission.attachment.id, sha256(raw).hexdigest(), result,
            ))
    return results, submissions, failed


async def _collection_window(args, number, channel, report):
    opened = closed = None
    if args.start is not None:
        war = War(args.shard, number, args.start, args.end)
    else:
        now = datetime.now(UTC)
        opened, closed = await latest_statistics_window(channel, now)
        war = War(args.shard, number, opened.created_at, closed.created_at if closed else now)
        report(f"Объявление об открытии: {opened.jump_url}")
        if closed:
            report(f"Объявление о закрытии: {closed.jump_url}")
    return war, opened, closed


async def collect(args, number, *, token=None, report=print, inspect_image=None, confirm=None):
    async with _discord_channel(token) as channel:
        war, opened, closed = await _collection_window(args, number, channel, report)
        report(f"Канал {CHANNEL_ID}, Live-{war.shard}, война {number}, "
              f"{war.start} — {war.end}")
        latest, issues = await latest_images(channel, war, opened=opened, closed=closed)
        for issue in issues:
            report(issue, file=sys.stderr)
        if not latest:
            report("Нет доступных снимков. Проверьте период, права и Message Content Intent.")
            return 1
        names = await server_names(channel.guild, latest)
        downloaded = await _download_images(latest, report)
        results, submissions, analysis_failed = _analyze_images(
            downloaded, names, args, report, inspect_image,
        )
        failed = bool(issues) or len(downloaded) != len(latest) or analysis_failed

        if args.sync_sheets:
            if failed:
                raise ValueError("Исправьте ошибки сбора перед записью в Google Sheets")
            question = (f"Записать результаты {len(submissions)} игроков "
                        f"за Live-{war.shard}, войну №{war.number} и обновить топ с именами и графиками?")
            accepted = (confirm(question) if confirm else
                        input(question + " [д/Н] ").strip().lower() in {"д", "да", "y", "yes"})
            if not accepted:
                report("Запись отменена.")
                return 0
            title, count, results = await sync_sheets(war, submissions, names, channel.guild)
            report(f"Google Sheets · {title} · новых записей {count}")
        if args.generate is not None or args.gui:
            if failed:
                raise ValueError("Исправьте ошибки сбора перед генерацией")
            return render_output(args, results, names)
        return int(failed)


async def sync_sheets(war, submissions, names, guild):
    with await asyncio.to_thread(connect) as sheets:
        return await sheets.sync_with_names(
            war.shard, war.number, submissions, names, lambda ids: server_names(guild, ids),
        )


async def from_sheets(args, war_number, *, token=None):
    def load():
        with connect() as sheets:
            return sheets.load(args.shard, war_number)

    results = await asyncio.to_thread(load)
    async with _discord_channel(token) as channel:
        names = await server_names(channel.guild, results)
    return render_output(args, results, names)


def parse_args(argv=None, config=Path("secrets/discord.toml")):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--shard", type=int, choices=(1, 2, 3))
    parser.add_argument("--war", type=int, help="номер войны для выбранного периода")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--gui", action="store_true", help="открыть окно сбора, проверки и генерации")
    mode.add_argument("--generate", type=int, metavar="НОМЕР",
                        help="создать PNG для указанного номера войны")
    parser.add_argument("--background", type=Path, metavar="ФАЙЛ",
                        help="фон сводной картинки (PNG, JPEG или WebP)")
    parser.add_argument("--start", type=datetime.fromisoformat)
    parser.add_argument("--end", type=datetime.fromisoformat)
    parser.add_argument("--review", action="store_true")
    parser.add_argument("--scores", action="store_true")
    sheets = parser.add_mutually_exclusive_group()
    sheets.add_argument("--sync-sheets", action="store_true",
                        help="записать проверенные результаты в Google Sheets")
    sheets.add_argument("--from-sheets", action="store_true",
                        help="взять результаты из Google Sheets для генерации")
    sheets.add_argument("--check-sheets", action="store_true",
                        help="войти в Google и проверить чтение таблицы")
    parser.add_argument("--switch-account", action="store_true",
                        help="выбрать другой аккаунт Google при проверке таблицы")
    args = parser.parse_args(argv)
    if args.switch_account and not args.check_sheets:
        parser.error("--switch-account используется вместе с --check-sheets")
    if args.background is not None:
        if args.generate is None:
            parser.error("--background используется вместе с --generate")
        if not args.background.is_file():
            parser.error(f"Файл фона не найден — {args.background}")
    if any(n is not None and n < 1 for n in (args.war, args.generate)):
        parser.error("Введите положительный номер войны")
    if args.generate is not None and args.war is not None and args.generate != args.war:
        parser.error("Номера войны должны совпадать")
    if args.from_sheets:
        if args.start or args.end or args.review or args.scores:
            parser.error("--from-sheets загружает уже проверенные результаты за номер войны")
        if args.generate is None and (not args.gui or args.war is None):
            parser.error("Укажите --generate НОМЕР или --gui --war НОМЕР")
    elif not args.check_sheets:
        if args.war is None and args.generate is None:
            parser.error("Укажите номер войны через --war или --generate")
        if (args.start is None) != (args.end is None):
            parser.error("Для ручного периода укажите одновременно --start и --end")
        if args.start is not None:
            try:
                War(args.shard or 1, args.generate or args.war, args.start, args.end)
            except ValueError as exc:
                parser.error(str(exc))
    try:
        defaults = tomllib.loads(config.read_text(encoding="utf-8"))
    except FileNotFoundError:
        defaults = {}
    except (OSError, ValueError) as exc:
        parser.error(f"{config} — {exc}")
    if args.shard is None:
        args.shard = defaults.get("shard", 1)
    if type(args.shard) is not int or args.shard not in (1, 2, 3):
        parser.error("Допустимые значения shard — 1, 2, 3")
    return args


def main():
    args = parse_args()
    try:
        if args.check_sheets:
            with connect(switch_account=args.switch_account) as sheets:
                print(f"Google Sheets · доступна таблица «{sheets.title()}»")
            return 0
        number = args.generate or args.war
        if args.gui:
            from .ui import launch
            return launch(args=args)
        if args.from_sheets:
            outcome = asyncio.run(from_sheets(args, number))
        else:
            outcome = asyncio.run(collect(args, number))
        return outcome
    except (OSError, ValueError, discord.DiscordException, EOFError) as exc:
        print(f"Ошибка сбора. {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
