"""Assign a Discord submission to one player before processing its images."""

from collections.abc import Iterable
from dataclasses import dataclass


@dataclass(frozen=True)
class SubmissionIdentity:
    sender_id: int
    player_id: int


def identify_player(sender_id: int, mentioned_player_ids: Iterable[int]) -> SubmissionIdentity:
    """Pass only explicit user mentions from the message containing the images."""
    players = set(mentioned_player_ids)
    if len(players) > 1:
        raise ValueError("Укажи только одного игрока в сообщении со скриншотом.")
    return SubmissionIdentity(sender_id, next(iter(players), sender_id))
