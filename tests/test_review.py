import unittest
from contextlib import redirect_stdout
from io import StringIO
from unittest.mock import patch

from foxhole_stats.__main__ import review
from foxhole_stats.domain.categories import Category
from foxhole_stats.domain.models import FieldResult, JournalResult


class ReviewTests(unittest.TestCase):
    def setUp(self):
        self.result = JournalResult(tuple(
            FieldResult(c, 42, "Неоднозначная цифра", 0.62, 0.05)
            if c == Category.REPAIR else FieldResult(c, 100)
            for c in Category
        ))

    def test_uncertain_guess_is_not_accepted(self):
        field = self.result.fields[5]
        self.assertIsNone(field.value)
        self.assertEqual(field.detected, 42)
        self.assertTrue(self.result.needs_review)

    def test_invalid_correction(self):
        for value in (-1, 1.5, True, None, "2"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.result.correct(Category.REPAIR, value)

    def test_manual_zero_preserves_original(self):
        with patch("builtins.input", side_effect=["-2", "0"]), redirect_stdout(StringIO()):
            fixed = review(self.result)
        field = fixed.fields[5]
        self.assertFalse(fixed.needs_review)
        self.assertEqual(field.value, 0)
        self.assertEqual(field.detected, 42)
        self.assertEqual(field.min_score, 0.62)
        self.assertTrue(self.result.needs_review)

    def test_skip(self):
        with patch("builtins.input", return_value=""), redirect_stdout(StringIO()):
            self.assertTrue(review(self.result).needs_review)
