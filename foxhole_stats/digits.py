"""Read a cropped row of separated, light digits on a dark background."""

from string import digits

from PIL import Image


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
