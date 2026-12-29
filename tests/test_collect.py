import unittest
from datetime import UTC, datetime, timedelta
from functools import partial
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from PIL import Image

from foxhole_stats.collect import collect
from foxhole_stats.integrations.discord import latest_images, latest_statistics_window, server_names
from foxhole_stats.integrations.warapi import War, current_war


class CollectionTests(unittest.IsolatedAsyncioTestCase):
    async def test_downloads_finish_before_analysis_and_are_cached_by_attachment_id(self):
        start = datetime(2026, 11, 28, tzinfo=UTC)
        args = SimpleNamespace(shard=1, start=start, end=start + timedelta(days=2),
                               review=False, sync_sheets=False, generate=None, gui=False)
        image_bytes = BytesIO()
        with Image.new("RGB", (1, 1)) as image:
            image.save(image_bytes, format="PNG")

        calls = []

        async def download(player):
            calls.append(("download", player))
            if player == 2 and calls.count(("download", player)) == 1:
                raise OSError("download failed")
            return image_bytes.getvalue()

        def inspect_image(image, name, message_id):
            calls.append(("inspect", message_id))
            self.assertEqual(image.size, (1, 1))
            return SimpleNamespace(needs_review=False)

        latest = {
            player: SimpleNamespace(
                identity=SimpleNamespace(sender_id=player),
                message_id=player,
                attachment=SimpleNamespace(id=100 + player, read=partial(download, player)),
            )
            for player in (1, 2, 3)
        }

        report = MagicMock()
        with (
            TemporaryDirectory() as directory,
            patch("foxhole_stats.collect.discord_client"),
            patch("foxhole_stats.collect.text_channel"),
            patch("foxhole_stats.collect.latest_images", return_value=(latest, [])),
            patch("foxhole_stats.collect.server_names", return_value={}),
        ):
            cache = Path(directory) / "attachments"
            with patch("foxhole_stats.collect.ATTACHMENT_CACHE", cache):
                status = await collect(args, 142, token="test-token", report=report,
                                       inspect_image=inspect_image)
                self.assertEqual(status, 1)
                self.assertEqual(calls, [
                    ("download", 1), ("download", 2), ("download", 3),
                    ("inspect", 1), ("inspect", 3),
                ])
                self.assertEqual({path.name for path in cache.iterdir()}, {"101", "103"})
                self.assertEqual((cache / "101").read_bytes(), image_bytes.getvalue())

                status = await collect(args, 142, token="test-token", report=report,
                                       inspect_image=inspect_image)
                self.assertEqual(status, 0)
                self.assertEqual(calls[5:], [
                    ("download", 2), ("inspect", 1), ("inspect", 2), ("inspect", 3),
                ])
                self.assertEqual({path.name for path in cache.iterdir()}, {"101", "102", "103"})

    async def test_sync_requires_valid_images_and_confirmation(self):
        start = datetime(2026, 11, 28, tzinfo=UTC)
        args = SimpleNamespace(shard=1, start=start, end=start + timedelta(days=2),
                               review=False, sync_sheets=True, generate=None, gui=False)
        submission = SimpleNamespace(identity=SimpleNamespace(sender_id=2), message_id=3,
                                     attachment=SimpleNamespace(id=4))
        confirm = MagicMock(return_value=False)
        result = SimpleNamespace(needs_review=False)
        run = partial(collect, args, 142, token="test", report=MagicMock(),
                      inspect_image=MagicMock(return_value=result), confirm=confirm)
        with (
            TemporaryDirectory() as directory,
            patch("foxhole_stats.collect.ATTACHMENT_CACHE", Path(directory)),
            patch("foxhole_stats.collect.discord_client"),
            patch("foxhole_stats.collect.text_channel"),
            patch("foxhole_stats.collect.latest_images", return_value=({1: submission}, [])),
            patch("foxhole_stats.collect.server_names", return_value={1: "Игрок"}),
            patch("foxhole_stats.collect.sync_sheets", return_value=("Stats", 1, {})) as sync,
        ):
            path = Path(directory) / "4"
            path.write_bytes(b"invalid")
            with self.assertRaisesRegex(ValueError, "перед записью"):
                await run()
            confirm.assert_not_called()

            with Image.new("RGB", (1, 1)) as image:
                image.save(path, format="PNG")
            self.assertEqual(await run(), 0)
            confirm.assert_called_once()
            sync.assert_not_awaited()

            confirm.return_value = True
            self.assertEqual(await run(), 0)
            sync.assert_awaited_once()
            saved, = sync.await_args.args[1]
            self.assertEqual((saved.player_id, saved.sender_id, saved.message_id,
                              saved.attachment_id, saved.result), (1, 2, 3, 4, result))

    async def test_latest_announcement_pair_and_exclusive_bounds(self):
        start = datetime(2026, 11, 28, 14, 5, tzinfo=UTC)
        end = start + timedelta(days=2)
        channel = MagicMock()

        def message(mid, stamp, text="", *, image=False):
            return SimpleNamespace(
                id=mid, created_at=stamp, content=text,
                author=SimpleNamespace(bot=False, id=22),
                attachments=[SimpleNamespace(filename="journal.png", content_type=None)] if image else [],
            )

        opened = message(3, start, "<@&123456> Статистика открыта!")
        closed = message(5, end, "СТАТИСТИКА ЗАКРЫТА")
        real = message(4, end, image=True)
        after = message(6, end, image=True)
        channel.history.return_value.__aiter__.return_value = [
            message(7, end + timedelta(hours=1), "Статистика закрыта!"), after, closed,
            real, opened, message(2, start - timedelta(days=1), "Статистика закрыта"),
        ]
        self.assertEqual(await latest_statistics_window(channel, end + timedelta(days=1)),
                         (opened, closed))
        latest, _ = await latest_images(channel, War(1, 142, start, end),
                                        opened=opened, closed=closed)
        self.assertEqual(latest[22].message_id, real.id)
        self.assertEqual(channel.history.call_args.kwargs["after"], opened)
        self.assertEqual(channel.history.call_args.kwargs["before"], closed)

    async def test_old_closure_does_not_end_current_window(self):
        channel = MagicMock()
        author = SimpleNamespace(bot=False)
        opened = SimpleNamespace(content="Статистика   ОТКРЫТА !", author=author, attachments=[])
        closed = SimpleNamespace(content="Статистика закрыта", author=author, attachments=[])
        channel.history.return_value.__aiter__.return_value = [opened, closed]
        self.assertEqual(await latest_statistics_window(channel, datetime.now(UTC)), (opened, None))
        channel.history.return_value.__aiter__.return_value = [closed]
        with self.assertRaisesRegex(ValueError, "не найдено объявление"):
            await latest_statistics_window(channel, datetime.now(UTC))

    async def test_latest_by_owner_in_one_channel(self):
        start = datetime(2026, 12, 1, tzinfo=UTC)
        war = War(1, 123, start, start + timedelta(days=1))
        channel = MagicMock()

        def message(mid, sender, content, files):
            return SimpleNamespace(
                id=mid, created_at=start + timedelta(hours=mid),
                author=SimpleNamespace(id=sender, bot=False), content=content,
                attachments=[SimpleNamespace(filename=f, content_type=None) for f in files],
            )

        channel.history.return_value.__aiter__.return_value = [
            message(24, 10, "", ["outside.png"]),
            message(5, 10, "<@20> <@30>", ["unknown.png"]),
            message(4, 10, "<@!20> <@20>", ["a.png", "b.PNG", "file.txt"]),
            message(3, 20, "", ["old.png"]),
            message(2, 10, "", ["file.txt"]),
            message(0, 10, "<@&30>", ["start.jpg"]),
        ]
        latest, issues = await latest_images(channel, war)
        self.assertEqual(len(issues), 1)
        self.assertEqual(set(latest), {10, 20})
        self.assertEqual(latest[20].attachment.filename, "b.PNG")
        self.assertEqual(latest[20].identity.sender_id, 10)
        self.assertEqual(latest[10].message_id, 0)
        self.assertFalse(channel.history.call_args.kwargs["oldest_first"])

    async def test_names_separate_from_ids(self):
        guild = SimpleNamespace(fetch_member=AsyncMock(return_value=SimpleNamespace(
            display_name="Игрок",
        )))
        self.assertEqual(await server_names(guild, [10, 20]), {10: "Игрок", 20: "Игрок"})

    @patch("foxhole_stats.integrations.warapi.urlopen")
    def test_current_war(self, request):
        request.return_value = BytesIO(
            b'{"warNumber":42,"conquestStartTime":1000,"conquestEndTime":null}'
        )
        war = current_war(2)
        self.assertIn("live-2.", request.call_args.args[0])
        self.assertEqual(war.number, 42)
        self.assertEqual(war.start, datetime.fromtimestamp(1, UTC))
        self.assertIsNone(war.end)


class SettingsTests(unittest.TestCase):
    def test_local_defaults_and_explicit_overrides(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory

        from foxhole_stats.collect import parse_args

        with TemporaryDirectory() as directory:
            config = Path(directory) / "discord.toml"
            self.assertEqual(parse_args(["--war", "142"], config).shard, 1)
            config.write_text("channel = 123456789012345678\nshard = 2\n")
            args = parse_args(["--war", "142"], config)
            self.assertEqual((args.war, args.shard), (142, 2))
            args = parse_args(["--war", "142", "--shard", "1"], config)
            self.assertEqual((args.war, args.shard), (142, 1))
