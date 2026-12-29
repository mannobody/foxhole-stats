"""Read one guild channel via Discord's HTTP API without a gateway session."""

import re
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

import discord

from ..domain.models import SubmissionIdentity
from ..submissions import identify_player
from .warapi import War

CHANNEL_ID = 940355471439720499
ROLE_MENTION = re.compile(r"<@&[0-9]+>")


async def latest_statistics_window(channel, now):
    """Return announcement messages delimiting the latest collection window."""
    closed = None
    async for message in channel.history(limit=None, oldest_first=False, before=now):
        if message.author.bot or message.attachments:
            continue
        text = ROLE_MENTION.sub(" ", message.content)
        text = " ".join(text.casefold().split()).rstrip(" .!?…")
        if text == "статистика закрыта":
            closed = message
        elif text == "статистика открыта":
            return message, closed
    raise ValueError("В канале не найдено объявление «Статистика открыта». "
                     "Проверьте Message Content Intent или укажите --start и --end.")


@dataclass(frozen=True)
class Submission:
    identity: SubmissionIdentity
    message_id: int
    attachment: discord.Attachment
    created_at: datetime


async def latest_images(
    channel, war: War, *, opened=None, closed=None,
) -> tuple[dict[int, Submission], list[str]]:
    """First match in descending history wins, even if its OCR later fails."""
    latest = {}
    issues = []
    end = war.end or datetime.now(UTC)
    if war.start >= end:
        raise ValueError("Период сбора ещё не начался")
    # Discord's after cursor is exclusive. Include the first millisecond.
    after = opened if opened is not None else war.start - timedelta(milliseconds=1)
    before = closed if closed is not None else end
    history = channel.history(limit=None, oldest_first=False, after=after, before=before)
    async for message in history:
        after_start = message.id > opened.id if opened else message.created_at >= war.start
        before_end = message.id < closed.id if closed else message.created_at < end
        if message.author.bot or not (after_start and before_end):
            continue
        image = next((
            a for a in reversed(message.attachments)
            if (a.content_type or "").startswith("image/")
            or Path(a.filename).suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"}
        ), None)
        if image is None:
            continue
        explicit = {int(uid) for uid in re.findall(r"<@!?([0-9]+)>", message.content)}
        try:
            identity = identify_player(message.author.id, explicit)
        except ValueError as exc:
            issues.append(f"{message.id} — {exc}")
            continue
        latest.setdefault(identity.player_id, Submission(
            identity, message.id, image, message.created_at,
        ))
    return latest, issues


async def server_names(guild, player_ids):
    """Keep transient display names separate from the stored Discord IDs."""
    names = {}
    for player_id in player_ids:
        try:
            member = await guild.fetch_member(player_id)
        except discord.NotFound:
            continue
        names[player_id] = member.display_name
    return names
