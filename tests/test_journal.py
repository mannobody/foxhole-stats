import unittest
from pathlib import Path

from PIL import Image

from foxhole_stats.domain.categories import Category
from foxhole_stats.recognition._font import FONT
from foxhole_stats.journal import NeedsReview, read_journal, recognize_journal
from foxhole_stats.recognition.journal import _parse_number
from foxhole_stats.recognition.segmentation import COLUMNS


EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
# Manual transcription, in display order.
EXPECTED = {
    "1.png": [
        4687, 1199, 29521, 4623, 17917, 1549, 3818, 13, 1, 0, 0, 0,
        384875, 48712, 1839578,
    ],
    "image.png": [
        5724, 139, 115035, 3634, 4247, 401, 1688, 6, 0, 0, 0, 0,
        0, 0, 34912,
    ],
    "Foxhole_Screenshot_2026.11.29_-_09.46.49.12.png": [
        15524, 825, 168163, 3370, 3869, 1300, 12, 0, 0, 0, 0, 5206,
        10148, 279585, 453191,
    ],
}


class JournalTests(unittest.TestCase):
    def test_examples(self):
        for name, expected in EXPECTED.items():
            with self.subTest(name=name):
                path = EXAMPLES / name
                if not path.exists():
                    self.skipTest(f"Нет локального файла {name}")
                with Image.open(path) as image:
                    values = read_journal(image)
                self.assertEqual(list(values.values()), expected)

    def panel(self, columns=COLUMNS.values()):
        image = Image.new("L", (800, 600), 200)
        image.paste(20, (100, 50, 700, 500))
        zero = Image.frombytes("L", (8, 12), FONT["0"])
        for i, column in enumerate(columns):
            x, y = 100 + column, 60 + i * 30
            image.paste(255, (110, y, 115, y + 12))
            image.paste(255, (x - 10, y + 3, x - 3, y + 12))
            for offset in (4, 9):
                image.paste(255, (x, y + offset, x + 1, y + offset + 2))
            image.paste(zero, (x + 9, y))
        return image

    def test_local_discord_journals(self):
        folder = EXAMPLES.parent / "data" / "discord-attachments"
        expected = {
            "1576140410181386280": [
                123980, 3327, 316441, 16640, 35213, 6822, 2490, 10, 1, 0, 0, 0, 0, 5, 95050,
            ],
            "1576150145802707165": [
                14005, 130, 52884, 428, 1376, 1087, 417, 1, 1, 0, 1000, 0, 0, 131, 5350,
            ],
            "1576156156550840460": [
                69191, 3232, 477895, 12981, 91623, 5506, 428, 2, 1, 0, 756, 5708, 41200, 79599, 923754,
            ],
            "1576182137688817776": [
                26885, 812, 299820, 13460, 20661, 2243, 194, 2, 1, 0, 0, 0, 93209, 69655, 845470,
            ],
            "1576184681857024021": [
                47313, 4298, 1018887, 9601, 14347, 9010, 756, 2, 2, 0, 0, 1960, 1500, 133798, 394090,
            ],
            "1576227847897485393": [
                37209, 2297, 373797, 2971, 9419, 3745, 1812, 2, 4, 0, 0, 0, 5000, 368, 104935,
            ],
            "1576248788203602270": [
                20583, 2734, 670760, 26531, 19558, 1391, 1025, 1, 2, 0, 0, 1800, 0, 5, 213085,
            ],
            "1576257567481667644": [
                18778, 101, 17415, 56, 582, 1166, 435, 5, 0, 0, 0, 0, 2694, 2874, 4301,
            ],
        }
        for name, values in expected.items():
            with self.subTest(name=name):
                if not (folder / name).exists():
                    self.skipTest("Нет локального снимка")
                with Image.open(folder / name) as image:
                    self.assertEqual(list(read_journal(image).values()), values)

    def test_cursor_beside_last_row(self):
        image = self.panel()
        image.paste(20, (100, 500, 700, 530))
        image.paste(255, (420, 490, 430, 509))
        self.assertEqual(list(read_journal(image).values()), [0] * 15)

    def test_synthetic_panel(self):
        self.assertEqual(list(read_journal(self.panel()).values()), [0] * 15)

    def test_tightly_cropped_panel_without_header(self):
        image = self.panel().crop((100, 54, 495, 498))
        categories = list(Category)
        for i, category in enumerate(categories):
            digit = Image.frombytes("L", (8, 12), FONT[str(i % 10)])
            image.paste(digit, (COLUMNS[category] + 9, 6 + i * 30))
        self.assertEqual(list(read_journal(image).values()), [i % 10 for i in range(15)])

    def test_labels_at_different_positions(self):
        columns = [100 + 11 * index for index in range(len(Category))]
        image = self.panel(columns)
        expected = []
        for i, column in enumerate(columns):
            digit = i % 10
            image.paste(Image.frombytes("L", (8, 12), FONT[str(digit)]),
                        (100 + column + 9, 60 + i * 30))
            expected.append(digit)
        self.assertEqual(list(read_journal(image).values()), expected)

    def test_missing_first_digit_after_colon(self):
        image = self.panel()
        x = 100 + COLUMNS[Category.ENEMY_DAMAGE] + 9
        image.paste(20, (x, 60, x + 8, 72))
        image.paste(Image.frombytes("L", (8, 12), FONT["2"]), (x + 9, 60))
        result = recognize_journal(image)
        self.assertEqual([field.value for field in result.fields], [None] + [0] * 14)

    def test_header_aligned_with_stat_rows(self):
        image = self.panel()
        image.paste(20, (100, 25, 700, 50))
        image.paste(255, (110, 30, 200, 42))
        self.assertEqual(list(read_journal(image).values()), [0] * 15)

    def test_dark_margins_with_aligned_header(self):
        image = self.panel()
        image.paste(20, (100, 25, 700, 50))
        image.paste(255, (110, 30, 200, 42))
        # A few scanlines still show the true panel edges.
        image.paste(20, (91, 25, 100, 490))
        image.paste(20, (700, 25, 709, 490))
        x = 100 + COLUMNS[Category.ENEMY_DAMAGE] + 9
        image.paste(Image.frombytes("L", (8, 12), FONT["4"]), (x, 60))
        self.assertEqual(list(read_journal(image).values()), [4] + [0] * 14)

    def test_faint_upper_colon_dot(self):
        image = self.panel()
        x = 100 + next(iter(COLUMNS.values()))
        image.paste(112, (x, 64, x + 1, 66))
        self.assertEqual(list(read_journal(image).values()), [0] * 15)

    def test_missing_colons_with_header(self):
        image = self.panel()
        image.paste(20, (100, 25, 700, 50))
        image.paste(255, (110, 30, 200, 42))
        expected = []
        for i, column in enumerate(COLUMNS.values()):
            x, y = 100 + column, 60 + i * 30
            image.paste(20, (x, y, x + 1, y + 12))
            digit = i % 10
            image.paste(Image.frombytes("L", (8, 12), FONT[str(digit)]), (x + 9, y))
            expected.append(digit)
        self.assertEqual(list(read_journal(image).values()), expected)

    def test_missing_middle_row(self):
        image = self.panel()
        image.paste(20, (100, 200, 700, 230))
        result = recognize_journal(image)
        self.assertEqual([f.value for f in result.fields], [0] * 5 + [None] + [0] * 9)
        self.assertTrue(result.needs_review)
        fixed = result.correct(result.fields[5].category, 123)
        self.assertFalse(fixed.needs_review)
        self.assertEqual(fixed.fields[5].value, 123)
        self.assertIsNone(result.fields[5].value)

    def test_missing_first_row_is_ambiguous(self):
        image = self.panel()
        image.paste(20, (100, 50, 700, 80))
        with self.assertRaises(NeedsReview):
            recognize_journal(image)

    def test_multiple_bad_numbers(self):
        image = self.panel()
        image.paste(20, (315, 60, 350, 73))
        image.paste(20, (328, 90, 350, 103))
        result = recognize_journal(image)
        self.assertEqual([f.value for f in result.fields], [None, None] + [0] * 13)
        self.assertTrue(result.correct(result.fields[0].category, 0).needs_review)

    def test_missing_panel(self):
        with self.assertRaises(NeedsReview):
            read_journal(Image.new("RGB", (1920, 1080)))

    def test_grouping(self):
        self.assertEqual(_parse_number("1,839,578"), 1839578)
        self.assertEqual(_parse_number("0"), 0)
        for text in ("", "00", "1,", "1,23", "1234", "1,,234", ",123"):
            with self.subTest(text=text), self.assertRaises(NeedsReview):
                _parse_number(text)

    @unittest.skipUnless((EXAMPLES / "1.png").exists(), "Нет локального файла")
    def test_missing_value(self):
        with Image.open(EXAMPLES / "1.png") as image:
            image.paste("black", (223, 45, 280, 68))
            with self.assertRaisesRegex(NeedsReview, "Урон вражеским игрокам"):
                read_journal(image)
