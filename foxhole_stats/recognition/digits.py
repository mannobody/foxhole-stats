"""Read a cropped row of separated, light digits on a dark background."""

from math import hypot, sumprod
from statistics import mean
from string import digits

from PIL import Image

from ._font import FONT, MEDIUM, NARROW, SMALL


class NeedsReview(ValueError):
    """The crop could not be read reliably."""


def _mask(image):
    gray = image.convert("L")
    limits = gray.getextrema()
    if not limits or limits[1] - limits[0] < 30:
        raise NeedsReview("Insufficient contrast")
    return gray.point(lambda v: 255 if v > sum(limits) / 2 else 0)


def _normalize(mask):
    cropped = mask.crop(mask.getbbox())
    scaled = cropped.resize((24, 36), Image.Resampling.BOX)
    return {i for i, pixel in enumerate(scaled.tobytes()) if pixel >= 128}


def _glyphs(mask):
    # A blank column separates adjacent digits.
    columns, _ = mask.getprojection()
    left = None
    for x, occupied in enumerate([*columns, 0]):
        if occupied and left is None:
            left = x
        elif not occupied and left is not None:
            yield left, mask.crop((left, 0, x, mask.height))
            left = None


def read_digits(image, templates, *, min_score=0.80, min_gap=0.05):
    """Return digit text. Thresholds are provisional until tested on game crops."""
    if set(templates) != set(digits):
        raise ValueError("Provide one template per digit from 0 to 9")
    refs = {key: _normalize(_mask(value)) for key, value in templates.items()}
    if not all(refs.values()):
        raise ValueError("Empty digit template")
    result = []
    for left, crop in _glyphs(_mask(image)):
        glyph = _normalize(crop)
        scores = sorted(
            ((len(glyph & ref) / len(glyph | ref), key)
             for key, ref in refs.items()), reverse=True
        )
        score, digit = scores[0]
        if score < min_score or score - scores[1][0] < min_gap:
            raise NeedsReview(f"Uncertain glyph at x={left}")
        result.append(digit)
    return "".join(result)


def _pixels(crop):
    return crop.resize((8, 12), Image.Resampling.BILINEAR).tobytes()


def _vector(pixels):
    center = mean(pixels)
    values = [v - center for v in pixels]
    norm = hypot(*values)
    if not norm:
        raise NeedsReview("Нет контраста")
    return [v / norm for v in values]


_REFERENCES = {digit: _vector(pixels) for digit, pixels in FONT.items()}
_SMALL = {k: _vector(v) for k, v in SMALL.items()}
_NARROW = _SMALL | {k: _vector(v) for k, v in NARROW.items()}
_MEDIUM = {k: _vector(v) for k, v in MEDIUM.items()}


def match_digit(crop: Image.Image) -> tuple[str, float, float]:
    # Normalized correlation retains the antialiasing of small strokes.
    vector = _vector(_pixels(crop))
    extra = _SMALL if crop.height <= 9 else _MEDIUM if crop.height <= 11 else {}
    if crop.size == (5, 7):
        extra = _NARROW
    scores = sorted(
        ((max(sumprod(vector, ref), sumprod(vector, extra.get(digit, ref))), digit)
         for digit, ref in _REFERENCES.items()),
        reverse=True,
    )
    score, digit = scores[0]
    return digit, score, score - scores[1][0]
