"""Locate the activity panel and its evenly spaced rows."""

import re
from collections import Counter
from statistics import median

from ..domain.categories import Category


def row_candidates(gray):
    # Between text lines the dark background spans the entire panel.
    spans = Counter()
    data = gray.tobytes()
    for offset in range(0, len(data), gray.width):
        spans.update(m.span() for m in re.finditer(
            rb"[\x00-\x50]{300,}", data[offset:offset + gray.width]
        ))
    # Dark margins can merge with the panel on most scanlines. Keep less
    # frequent spans so that the numbers can help identify the actual edges.
    for (left, right), count in spans.most_common(20):
        width = right - left
        if count < width / 100:
            continue
        panel = gray.crop((left, 0, right, gray.height))
        mask = panel.point(lambda p: 255 if p > 130 else 0)
        lines = []
        right_edges = {}
        for match in re.finditer(b"\x01+", bytes(mask.getprojection()[1])):
            top, bottom = match.span()
            # A cursor beside the text can extend the vertical projection.
            # Ignore distant islands only on abnormally tall lines.
            if 0.045 * width < bottom - top <= 0.065 * width:
                strip = mask.crop((0, top, width, bottom))
                columns = bytes(strip.getprojection()[0])
                gaps = list(re.finditer(rb"\x01\x00{24,}\x01", columns))
                gap = gaps[-1] if gaps else None
                if (gap and gap.start() > width * 0.25
                        and columns.rfind(b"\x01") - gap.end() < width * 0.04):
                    box = strip.crop((0, 0, gap.start() + 1, strip.height)).getbbox()
                    bottom = top + box[3]
                    top += box[1]
                    right_edges[top] = gap.start() + 1
            if 0.015 * width <= bottom - top <= 0.045 * width:
                lines.append((top, bottom))
        for pitch, block in _align(lines, width):
            rows = [
                panel.crop((0, t, right_edges.get(t, width), b)) if b > t else None for t, b in block
            ]
            yield pitch, rows, count >= width / 10


def _align(lines, width):
    # Require both endpoints. Guessing a missing first/last row could
    # assign every value to the wrong category.
    size = len(Category)
    for count in (size, size - 1):
        for i in range(len(lines) - count + 1):
            block = lines[i:i + count]
            starts = [t for t, _ in block]
            steps = [b - a for a, b in zip(starts, starts[1:])]
            pitch = median(steps)
            # Dark margins can widen the span. Cropping empty space beside
            # the statistics can narrow it without changing the row pitch.
            if not 0.044 * width <= pitch <= 0.080 * width:
                continue
            if any(not 0.28 * pitch <= bottom - top <= 0.65 * pitch
                   for top, bottom in block):
                continue
            grid = [block[0]]
            for step, line in zip(steps, block[1:]):
                if abs(step - 2 * pitch) <= pitch * 0.1:
                    grid.append((0, 0))
                elif abs(step - pitch) > pitch * 0.1:
                    break
                grid.append(line)
            else:
                if len(grid) == size:
                    yield pitch, grid
