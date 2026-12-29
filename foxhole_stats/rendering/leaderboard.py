"""Local PNG rankings from reviewed journals, keyed by Discord ID."""

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from ..domain.categories import Category
from ..domain.models import JournalResult
from .announcement import announcement
from .names import NameFont
from .summary import load_background, render_summary


def _font(size):
    for filename in ("DejaVuSans-Bold.ttf", "arialbd.ttf", "Arial Bold.ttf"):
        try:
            return ImageFont.truetype(filename, size)
        except OSError:
            continue
    raise OSError("Для рейтингов установите DejaVu Sans или Arial")


def _fit(text, font, width):
    if font.getlength(text) <= width:
        return text
    while text and font.getlength(text + "…") > width:
        text = text[:-1]
    return text + "…"


def render(war_number: int, category: Category, rows: list[tuple[str, int]]) -> Image.Image:
    if type(war_number) is not int or war_number < 1:
        raise ValueError("Введите положительный номер войны")
    image = Image.new("RGB", (1080, 222 + 76 * len(rows)), "#101c22")
    draw = ImageDraw.Draw(image)
    gold, white, muted = "#f4c572", "#f4f4ed", "#96afb6"
    draw.rectangle((0, 0, 1079, 7), fill=gold)
    label, title, body = _font(25), _font(42), _font(32)
    names_font = NameFont(body)
    draw.text((48, 54), f"Война №{war_number}", gold, font=label, anchor="lm")
    draw.text((1032, 54), "ТОП-10", muted, font=label, anchor="rm")
    heading = "Постройка и ремонт" if category == Category.BUILDING else category.value
    draw.text((48, 119), heading, white, font=title, anchor="lm")
    draw.line((48, 164, 1032, 164), fill="#486069", width=2)
    for rank, (name, value) in enumerate(rows, 1):
        y = 216 + 76 * (rank - 1)
        if rank % 2:
            draw.rectangle((32, y - 35, 1048, y + 35), fill="#1c2d35")
        color = gold if rank == 1 else white
        draw.text((55, y), f"{rank:02}", gold if rank <= 3 else muted, font=label, anchor="lm")
        score = f"{value:,}".replace(",", " ")
        draw.text((1024, y), score, color, font=body, anchor="rm")
        name = _fit(" ".join(name.split()), names_font, 860 - body.getlength(score))
        names_font.draw(draw, (132, y), name, color)
    return image


def build_rankings(results: dict[int, JournalResult], names: dict[int, str]):
    if not results:
        raise ValueError("Для рейтинга нужны проверенные результаты")
    scores = {uid: result.ranking_scores() for uid, result in results.items()}
    rankings = {}
    for category in Category:
        players = sorted(results, key=lambda uid: (-scores[uid][category], uid))
        rows = [(names[uid], scores[uid][category]) for uid in players[:10]]
        rankings[category] = rows
    return rankings


def generate(war_number: int, results: dict[int, JournalResult], names: dict[int, str],
             output: Path = Path("output"), *, background: Path | None = None) -> Path:
    rankings = build_rankings(results, names)
    mentions = build_rankings(results, {uid: f"<@{uid}>" for uid in results})
    message = announcement(war_number, mentions)
    folder = output / f"war-{war_number}"
    canvas = load_background(background)
    for category, rows in rankings.items():
        image = render(war_number, category, rows)
        folder.mkdir(parents=True, exist_ok=True)
        image.save(folder / f"{category.name.lower()}.png")
    render_summary(war_number, rankings, canvas).save(folder / "summary.png")
    (folder / "discord.txt").write_text(message, encoding="utf-8")
    return folder
