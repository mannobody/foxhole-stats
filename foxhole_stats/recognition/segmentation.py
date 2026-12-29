"""Separate the number after each label into digits and commas."""

from ..domain.categories import Category
from .digits import NeedsReview, _glyphs

# Russian label positions at a 30 px row pitch, used when the colon is obscured.
COLUMNS = {
    Category.ENEMY_DAMAGE: 208,
    Category.FRIENDLY_DAMAGE: 219,
    Category.ENEMY_STRUCTURE_DAMAGE: 286,
    Category.FRIENDLY_STRUCTURE_DAMAGE: 332,
    Category.BUILDING: 164,
    Category.REPAIR: 144,
    Category.HEALING: 163,
    Category.REVIVES: 186,
    Category.VEHICLES_CAPTURED: 207,
    Category.NEUTRAL_VEHICLE_SELF_DAMAGE: 300,
    Category.COLONIAL_VEHICLE_SELF_DAMAGE: 283,
    Category.WARDEN_VEHICLE_SELF_DAMAGE: 267,
    Category.MATERIALS_SUBMITTED: 155,
    Category.MATERIALS_GATHERED: 175,
    Category.SUPPLIES_DELIVERED: 198,
}


def _is_colon(part, pitch):
    if part.width > pitch * 0.09:
        return False
    _, top, _, bottom = part.getbbox()
    if not 0.18 * pitch <= bottom - top <= 0.30 * pitch:
        return False
    projection = part.getprojection()[1]
    dots = [y for y in range(top, bottom) if projection[y]]
    return any(b - a >= 0.12 * pitch for a, b in zip(dots, dots[1:]))


def _number_parts(row, pitch, column):
    threshold = 105 if pitch < 23 else 130
    parts = list(_glyphs(row.point(lambda p: 255 if p > threshold else 0)))
    # Find the delimiter from the right so punctuation inside a label is skipped.
    for index in range(len(parts) - 1, 0, -1):
        x, part = parts[index]
        if not _is_colon(part, pitch):
            continue
        if index + 1 == len(parts):
            raise NeedsReview("Число отсутствует")
        gap = parts[index + 1][0] - x - part.width
        if pitch * 0.16 <= gap <= pitch * 0.40:
            return parts[index + 1:]
        if gap > pitch * 0.40:
            raise NeedsReview("Возможен пропуск цифры")

    reference = column * pitch / 30
    for index, ((previous_x, previous), (x, part)) in enumerate(zip(parts, parts[1:]), 1):
        if not reference + pitch * 0.22 <= x <= reference + pitch * 0.56:
            continue
        _, top, _, bottom = part.getbbox()
        if not 0.28 * pitch <= bottom - top <= 0.46 * pitch:
            continue
        # A visible separator takes up some of the space after the label.
        _, previous_top, _, previous_bottom = previous.getbbox()
        max_gap = 0.4 if previous_bottom - previous_top < pitch * 0.28 else 0.55
        if pitch * 0.16 <= x - (previous_x + previous.width) <= pitch * max_gap:
            return parts[index:]
    raise NeedsReview("Не найдено начало числа")


def symbols(row, pitch, column):
    parts = _number_parts(row, pitch, column)
    previous_end = parts[0][0]
    for x, part in parts:
        # A missing digit can otherwise turn a short number into another
        # well-formed number.
        if x - previous_end > pitch * 0.25:
            raise NeedsReview("Возможен пропуск цифры")
        previous_end = x + part.width
        crop = row.crop((x, 0, x + part.width, row.height))
        if part.width > pitch * 0.34:
            # Thin antialiased bridges can join neighbouring digits.
            for threshold in (145, 155, 165, 175, 185):
                pieces = list(_glyphs(crop.point(lambda p: 255 if p > threshold else 0)))
                if len(pieces) >= 2 and all(piece.width <= pitch * 0.34 for _, piece in pieces):
                    break
            else:
                raise NeedsReview("Слипшиеся цифры")
        else:
            pieces = [(0, part)]
        for dx, piece in pieces:
            _, top, _, bottom = piece.getbbox()
            if top > pitch * 0.22 and bottom - top < pitch * 0.2:
                yield None
            elif 0.28 * pitch <= bottom - top <= 0.46 * pitch:
                yield crop.crop((dx, top, dx + piece.width, bottom))
            else:
                raise NeedsReview("Неизвестный символ")
