"""Measure and draw player names with the same per-character font fallback."""

from functools import lru_cache
from itertools import groupby

from PIL import ImageFont


@lru_cache(maxsize=32)
def _load(filename, size):
    try:
        return ImageFont.truetype(filename, size)
    except OSError:
        return None


def _mask(font, char):
    mask = font.getmask(char)
    return mask.size, bytes(mask)


@lru_cache(maxsize=32)
def _missing(font):
    # An unassigned code point gives the font's missing-glyph bitmap.
    return _mask(font, "\U0010ffff")


class NameFont:
    def __init__(self, primary):
        self.primary = primary
        self.fallbacks = (
            "DejaVuSans-Bold.ttf" if "Bold" in primary.getname()[1] else "DejaVuSans.ttf",
            "DejaVuSans.ttf", "NotoSansSymbols2-Regular.ttf",
            "NotoSansMath-Regular.ttf", "FreeSans.ttf", "cambria.ttc",
            "NotoSansSymbols-Regular.ttf", "seguisym.ttf", "Apple Symbols.ttf",
        )
        self.chars = {}

    def _select(self, char):
        if char.isascii():
            return self.primary
        if char not in self.chars:
            font = self.primary
            if _mask(font, char) == _missing(font):
                for filename in self.fallbacks:
                    candidate = _load(filename, font.size)
                    if candidate and _mask(candidate, char) != _missing(candidate):
                        font = candidate
                        break
            self.chars[char] = font
        return self.chars[char]

    def runs(self, text):
        for font, chars in groupby(text, self._select):
            yield font, "".join(chars)

    def getlength(self, text):
        return sum(font.getlength(run) for font, run in self.runs(text))

    def draw(self, draw, position, text, color, **kwargs):
        x, y = position
        ascent, descent = self.primary.getmetrics()
        baseline = y + round((ascent - descent) / 2)
        for font, run in self.runs(text):
            draw.text((x, baseline), run, color, font=font, anchor="ls", **kwargs)
            x += font.getlength(run)
