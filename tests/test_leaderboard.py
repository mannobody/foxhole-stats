import unittest
from contextlib import redirect_stderr
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from PIL import Image, ImageDraw

from foxhole_stats.collect import parse_args
from foxhole_stats.domain.categories import Category
from foxhole_stats.domain.models import FieldResult, JournalResult
from foxhole_stats.rendering.leaderboard import build_rankings, generate, render


class LeaderboardTests(unittest.TestCase):
    def test_explicit_number(self):
        with TemporaryDirectory() as directory:
            config = Path(directory) / "missing.toml"
            self.assertIsNone(parse_args(["--war", "42"], config).generate)
            self.assertEqual(parse_args(["--generate", "42"], config).generate, 42)
            for args in ([], ["--generate"], ["--generate", "0"], ["--generate", "-5"]):
                with self.assertRaises(SystemExit), redirect_stderr(StringIO()):
                    parse_args(args, config)

    def test_title_only_has_number(self):
        with patch.object(ImageDraw.ImageDraw, "text", autospec=True) as draw:
            render(42, Category.REPAIR, [])
        self.assertEqual([call.args[2] for call in draw.call_args_list],
                         ["Война №42", "ТОП-10", Category.REPAIR.value])

    def test_construction_ranks_by_building_plus_corrected_repairs(self):
        journal = JournalResult(tuple(FieldResult(c, 0) for c in Category))
        results = {
            1: journal.correct(Category.BUILDING, 100),
            2: journal.correct(Category.BUILDING, 60).correct(Category.REPAIR, 50),
        }
        rankings = build_rankings(results, {1: "Alex", 2: "Sam"})
        self.assertEqual(rankings[Category.BUILDING], [("Sam", 110), ("Alex", 100)])
        self.assertEqual(rankings[Category.REPAIR], [("Sam", 50), ("Alex", 0)])

    def test_corrected_top_ten(self):
        results = {uid: JournalResult(tuple(FieldResult(c, uid) for c in Category))
                   for uid in range(11)}
        results[0] = results[0].correct(Category.ENEMY_DAMAGE, 99)
        names = {uid: f"Игрок {uid}" for uid in results}
        with TemporaryDirectory() as directory, patch(
            "foxhole_stats.rendering.leaderboard.render", wraps=render
        ) as renderer:
            folder = generate(42, results, names, Path(directory))
            self.assertEqual(len(list(folder.glob("*.png"))), len(Category) + 1)
            rows = renderer.call_args_list[0].args[2]
            self.assertEqual(len(rows), 10)
            self.assertEqual(rows[0], ("Игрок 0", 99))
            with Image.open(folder / "enemy_damage.png") as image:
                image.verify()

    def test_discord_awards(self):
        from foxhole_stats.rendering.announcement import announcement

        rankings = {c: [(c.name, 50), ("second", 5), ("zero", 0), ("fourth", 0)]
                    for c in Category}
        with TemporaryDirectory() as directory:
            config = Path(directory) / "awards.toml"
            text = announcement(143, rankings, config)
            self.assertTrue(text.startswith("# 143 война топ\n@everyone"))
            self.assertIn("ENEMY_DAMAGE  @✠ Ударный полк I степени", text)
            self.assertIn("ENEMY_STRUCTURE_DAMAGE  @★ Железный легион I степени", text)
            self.assertIn("BUILDING  @⚒ Стальной молот I степени", text)
            self.assertIn("SUPPLIES_DELIVERED  @⊕ Отвага и долг I степени", text)
            self.assertNotIn("HEALING", text)
            self.assertNotIn("zero", text)
            config.write_text("building = [123, 456]", encoding="utf-8")
            self.assertIn("BUILDING  <@&123>\nsecond  <@&456>", announcement(143, rankings, config))
