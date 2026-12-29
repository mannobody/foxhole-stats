"""Five leaderboards on one shared, center-cropped background."""

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps

from ..domain.categories import Category
from .names import NameFont

SIZE = (1920, 1080)
PANELS = (
    (Category.ENEMY_DAMAGE, "ТОП УРОНА", 0, 0, 560),
    (Category.BUILDING, "ТОП СТРОЙКИ", 1360, 0, 560),
    (Category.ENEMY_STRUCTURE_DAMAGE, "ТОП УРОНА ТЕХ.", 0, 540, 560),
    (Category.HEALING, "ТОП ЛЕЧЕНИЯ", 560, 540, 800),
    (Category.SUPPLIES_DELIVERED, "ТОП ЛОГИСТИКИ", 1360, 540, 560),
)
MEDALS = ("#ffdb54", "#eef4ff", "#ffae58")


def load_background(path: Path | None) -> Image.Image:
    if path is None:
        return Image.new("RGB", SIZE, "#233039")
    try:
        with Image.open(path, formats=("JPEG", "PNG", "WEBP")) as source:
            upright = ImageOps.exif_transpose(source)
            fitted = ImageOps.fit(upright.convert("RGBA"), SIZE, Image.Resampling.LANCZOS)
            base = Image.new("RGB", SIZE, "#233039")
            base.paste(fitted, mask=fitted.getchannel("A"))
            return base
    except (OSError, Image.DecompressionBombError) as exc:
        raise ValueError(f"Не удалось открыть фон {path}. Выберите PNG, JPEG или WebP.") from exc


def _font(size, bold=True):
    suffix = "Bold" if bold else "Regular"
    for filename in (f"LiberationSansNarrow-{suffix}.ttf",
                     "arialnb.ttf" if bold else "arialn.ttf",
                     "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf",
                     "arialbd.ttf" if bold else "arial.ttf"):
        try:
            return ImageFont.truetype(filename, size)
        except OSError:
            continue
    raise OSError("Для рейтингов установите Liberation Sans Narrow, DejaVu Sans или Arial")


def _line(name, value, font, width):
    name = " ".join(name.split())
    score = "" if value is None else f" ({value:,})"
    if font.getlength(name + score) > width:
        while name and font.getlength(name + "…" + score) > width:
            name = name[:-1]
        name += "…"
    return name + score


def render_summary(war_number, rankings, background):
    image = background.copy()
    draw = ImageDraw.Draw(image, "RGBA")
    title, score_font, rank_font = _font(36), _font(29), _font(24)
    leader, regular = NameFont(_font(31)), NameFont(_font(31, False))
    for category, heading, x, y, width in PANELS:
        right = x + width - 24
        draw.rectangle((x, y, x + width - 1, y + 539), fill=(7, 17, 24, 215))
        draw.rectangle((x + 24, y + 23, x + 29, y + 52), "#dbb76c")
        draw.text((x + 45, y + 37), heading, "#fff9ec", font=title, anchor="lm")
        draw.line((x + 24, y + 70, right, y + 70), "#54636a", 2)
        for rank, (name, value) in enumerate(rankings[category], 1):
            baseline = y + 98 + (rank - 1) * 44 + (6 if rank > 3 else 0)
            podium = rank <= 3
            color = MEDALS[rank - 1] if podium else "#ebf1f3"
            if podium or rank % 2:
                draw.rectangle((x + 14, baseline - 20, right + 10, baseline + 20),
                               (255, 255, 255, 23 if podium else 9))
            if podium:
                draw.rectangle((x + 14, baseline - 20, x + 18, baseline + 20), color)
            draw.text((x + 59, baseline), f"{rank:02}", color if podium else "#a5b8bf",
                      font=rank_font, anchor="rm")
            score = f"{value:,}".replace(",", " ")
            draw.text((right, baseline), score, color, font=score_font, anchor="rm")
            font = leader if podium else regular
            line = _line(name, None, font, width - 114 - score_font.getlength(score))
            font.draw(draw, (x + 74, baseline), line, color)
    for x in (560, 1360):
        draw.line((x, 0, x, 1080), "#090e10", 6)
    draw.line((0, 540, 1920, 540), "#090e10", 6)
    title_y = 470
    if background.getpixel((0, 0)) == (35, 48, 57) and background.getcolors(1):
        title_y = 275
        draw.rectangle((563, 0, 1356, 536), fill=(6, 12, 16, 160))
        draw.text((960, 168), "ИТОГИ ПОЛКА", "#dbb76c", font=_font(40), anchor="mm")
        draw.line((880, 364, 1040, 364), "#dbb76c", 4)
    else:
        draw.rectangle((563, 408, 1356, 536), fill=(6, 12, 16, 215))
    draw.text((960, title_y), f"ВОЙНА №{war_number}", "#fff9ec", font=_font(76),
              anchor="mm")
    return image
