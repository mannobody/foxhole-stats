"""Read the activity log, retaining uncertain fields for review."""

import re

from PIL import Image

from ..domain.categories import Category
from ..domain.models import FieldResult, JournalResult
from .detector import row_candidates
from .digits import NeedsReview, match_digit
from .segmentation import COLUMNS, symbols


def _parse_number(text):
    if not re.fullmatch(r"0|[1-9][0-9]{0,2}(?:,[0-9]{3})*", text):
        raise NeedsReview("Проверьте число и разделители разрядов")
    return int(text.replace(",", ""))


def _read_field(row, pitch, category):
    if row is None:
        return FieldResult(category, None, "Строка не видна")
    text = []
    scores = []
    gaps = []
    reason = None
    detected = None
    try:
        for crop in symbols(row, pitch, COLUMNS[category]):
            if crop is None:
                text.append(",")
                continue
            digit, score, gap = match_digit(crop)
            text.append(digit)
            scores.append(score)
            gaps.append(gap)
        if not text:
            raise NeedsReview("Число отсутствует")
        detected = _parse_number("".join(text))
        if min(scores) < 0.68 or min(gaps) < 0.10:
            reason = "Неоднозначная цифра"
    except NeedsReview as exc:
        reason = str(exc)
    return FieldResult(
        category, detected, reason, min(scores, default=None), min(gaps, default=None)
    )


def recognize_journal(image: Image.Image) -> JournalResult:
    """Raise NeedsReview only when row alignment cannot be established."""
    best = None
    best_score = (-1, -1)
    for pitch, rows, well_supported in row_candidates(image.convert("L")):
        fields = tuple(
            _read_field(row, pitch, category)
            for category, row in zip(Category, rows, strict=True)
        )
        accepted = sum(not field.needs_review for field in fields)
        if accepted == len(fields):
            return JournalResult(fields)
        # A rare span needs corroboration from most of the expected rows.
        if not well_supported and accepted <= len(fields) // 2:
            continue
        score = accepted, sum(field.detected is not None for field in fields)
        if score > best_score:
            best, best_score = fields, score
    if best is None:
        raise NeedsReview("Не найден журнал из 15 строк")
    return JournalResult(best)


def read_journal(image: Image.Image) -> dict[str, int]:
    """Strict compatibility API for callers requiring a complete journal."""
    values = {}
    for field in recognize_journal(image).fields:
        if field.value is None:
            raise NeedsReview(f"{field.category} — {field.reason}")
        values[field.category.value] = field.value
    return values
