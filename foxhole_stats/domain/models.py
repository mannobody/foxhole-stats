"""Immutable recognition results and player identity."""

from dataclasses import dataclass, replace

from .categories import Category


@dataclass(frozen=True)
class SubmissionIdentity:
    sender_id: int
    player_id: int


@dataclass(frozen=True)
class FieldResult:
    category: Category
    detected: int | None
    reason: str | None = None
    min_score: float | None = None
    min_gap: float | None = None
    correction: int | None = None

    def __post_init__(self):
        for number in (self.detected, self.correction):
            if number is not None and (type(number) is not int or number < 0):
                raise ValueError("Ожидается целое неотрицательное число")
        if self.detected is None and not self.reason:
            raise ValueError("Укажите причину отсутствия значения")

    @property
    def value(self) -> int | None:
        """Only expose accepted numbers for downstream use."""
        if self.correction is not None:
            return self.correction
        return None if self.reason else self.detected

    @property
    def needs_review(self) -> bool:
        return self.value is None


@dataclass(frozen=True)
class JournalResult:
    fields: tuple[FieldResult, ...]

    def __post_init__(self):
        if tuple(field.category for field in self.fields) != tuple(Category):
            raise ValueError("Нарушен состав или порядок категорий журнала")

    @property
    def needs_review(self) -> bool:
        return any(field.needs_review for field in self.fields)

    def ranking_scores(self) -> dict[Category, int]:
        """Include repairs in construction without changing the recorded fields."""
        scores = {}
        for field in self.fields:
            value = field.value
            if value is None:
                raise ValueError("Для рейтинга нужны проверенные результаты")
            scores[field.category] = value
        scores[Category.BUILDING] += scores[Category.REPAIR]
        return scores

    def correct(self, category: Category, value: int) -> "JournalResult":
        if not isinstance(category, Category) or value is None:
            raise ValueError("Укажите категорию и значение")
        return JournalResult(tuple(
            replace(field, correction=value) if field.category == category else field
            for field in self.fields
        ))
