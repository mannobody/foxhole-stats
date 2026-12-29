import unittest
from string import digits

from PIL import Image, ImageDraw, ImageFont

from foxhole_stats.digits import NeedsReview, read_digits


def render(text):
    image = Image.new("L", (32 * len(text), 48))
    draw = ImageDraw.Draw(image)
    font = ImageFont.load_default(size=34)
    for i, char in enumerate(text):
        draw.text((32 * i, 0), char, fill=255, font=font)
    return image


class DigitTests(unittest.TestCase):
    templates = {d: render(d) for d in digits}

    def test_scaled_number_with_spaces(self):
        row = render("0 123 456 789")
        scaled = row.resize((row.width * 2, row.height * 2), Image.Resampling.NEAREST)
        self.assertEqual(read_digits(scaled, self.templates), digits)

    def test_unreadable(self):
        for char in (" ", "X", "-"):
            with self.subTest(char=char), self.assertRaises(NeedsReview):
                read_digits(render(char), self.templates)

    def test_tied_templates(self):
        with self.assertRaises(NeedsReview):
            read_digits(render("8"), {**self.templates, "3": self.templates["8"]})
