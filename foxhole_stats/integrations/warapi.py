"""Current Foxhole conquest window in UTC."""

import json
from dataclasses import dataclass
from datetime import UTC, datetime
from urllib.request import urlopen


@dataclass(frozen=True)
class War:
    shard: int
    number: int
    start: datetime
    end: datetime | None

    def __post_init__(self):
        if self.shard not in (1, 2, 3) or self.number < 1:
            raise ValueError("Проверьте номер войны и сервер")
        if self.start.utcoffset() is None or (self.end and self.end.utcoffset() is None):
            raise ValueError("Укажите часовой пояс дат")
        if self.end and self.end <= self.start:
            raise ValueError("Окончание должно быть позже начала")


def current_war(shard: int) -> War:
    if shard not in (1, 2, 3):
        raise ValueError("Выберите Live-1, Live-2 или Live-3")
    suffix = "" if shard == 1 else f"-{shard}"
    url = f"https://war-service-live{suffix}.foxholeservices.com/api/worldconquest/war"
    with urlopen(url, timeout=10) as response:
        data = json.load(response)
    try:
        start = data["conquestStartTime"]
        end = data["conquestEndTime"]
        if start is None:
            raise ValueError("Война ещё не началась")
        return War(
            shard, int(data["warNumber"]), datetime.fromtimestamp(start / 1000, UTC),
            datetime.fromtimestamp(end / 1000, UTC) if end is not None else None,
        )
    except (TypeError, KeyError, OverflowError) as exc:
        raise ValueError("Некорректный ответ War API") from exc
