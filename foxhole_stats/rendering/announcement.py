"""Discord announcement for the four regimental awards."""

from pathlib import Path
import tomllib

from ..domain.categories import Category

AWARDS = (
    (Category.ENEMY_DAMAGE, "✠ Ударный полк"),
    (Category.ENEMY_STRUCTURE_DAMAGE, "★ Железный легион"),
    (Category.BUILDING, "⚒ Стальной молот"),
    (Category.SUPPLIES_DELIVERED, "⊕ Отвага и долг"),
)


def announcement(number, rankings, config=Path("secrets/awards.toml")):
    roles = tomllib.loads(config.read_text(encoding="utf-8")) if config.exists() else {}
    blocks = [
        f"# {number} война топ\n"
        "@everyone Удачи на полях сражений! Встретимся в конце войны на этом же месте."
    ]
    for category, title in AWARDS:
        ids = roles.get(category.name.lower(), [])
        if not isinstance(ids, list) or len(ids) > 3 or any(
            type(uid) is not int or uid <= 0 for uid in ids
        ):
            raise ValueError(f"{config} — укажите до трёх числовых ID ролей для {title}")
        lines = []
        for i, (player, score) in enumerate(rankings[category][:3]):
            if score <= 0:
                continue
            award = f"<@&{ids[i]}>" if i < len(ids) else f"@{title} {'I' * (i+1)} степени"
            lines.append(f"{player}  {award}")
        if lines:
            blocks.append("\n".join(lines))
    if len(blocks) == 1:
        return ""
    return "\n\n".join(blocks)
