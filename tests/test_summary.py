import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image, ImageFont

from foxhole_stats.domain.categories import Category
from foxhole_stats.rendering.names import NameFont
from foxhole_stats.rendering.summary import _line, load_background, render_summary
from foxhole_stats.ui import war_number


class SummaryTests(unittest.TestCase):
    def test_badge_width_in_truncated_name(self):
        try:
            primary = ImageFont.truetype("LiberationSansNarrow-Bold.ttf", 35)
            ImageFont.truetype("NotoSansMath-Regular.ttf", 35)
        except OSError:
            self.skipTest("Requires Liberation Sans Narrow and Noto Sans Math")
        font = NameFont(primary)
        line = _line("[3rd] ⧋ Amadeus_LONG", 309994, font, 452)
        prefix, badge, rest = font.runs(line)
        self.assertEqual(badge[1], "⧋")
        self.assertIsNot(badge[0], primary)
        self.assertIs(prefix[0], primary)
        self.assertIs(rest[0], primary)
        self.assertTrue(line.endswith("… (309,994)"))
        self.assertLessEqual(font.getlength(line), 452)

    def test_war_input(self):
        self.assertEqual(war_number(" 143 "), 143)
        for text in ("", "0", "-2", "1.5", "Война"):
            with self.subTest(text=text), self.assertRaises(ValueError):
                war_number(text)
        with self.assertRaises(ValueError):
            war_number("143", expected=142)

    def test_background_and_number(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "фон.png"
            Image.new("RGB", (20, 50), "red").save(path)
            canvas = load_background(path)
        rankings = {c: [("Тест", 123)] * 10 for c in Category}
        summary = render_summary(143, rankings, canvas)
        self.assertEqual(summary.size, (1920, 1080))
        self.assertEqual(summary.getpixel((960, 100)), (255, 0, 0))
        self.assertNotEqual(summary.getpixel((10, 10)), (255, 0, 0))
        self.assertEqual(canvas.getpixel((10, 10)), (255, 0, 0))

    def test_invalid_background(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "invalid.png"
            path.write_bytes(b"invalid")
            with self.assertRaisesRegex(ValueError, "фон"):
                load_background(path)
