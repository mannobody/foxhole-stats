import unittest
from unittest.mock import patch

from foxhole_stats import collect
from foxhole_stats.domain.categories import Category
from foxhole_stats.gui_review import read_for_review
from foxhole_stats.journal import NeedsReview


class GuiTests(unittest.TestCase):
    def test_collection_opens_window_before_login(self):
        args = collect.parse_args(["--war", "142", "--review", "--gui"])
        with patch.object(collect, "parse_args", return_value=args), \
             patch("foxhole_stats.ui.launch", return_value=0) as launch, \
             patch.object(collect, "getpass", side_effect=AssertionError):
            self.assertEqual(collect.main(), 0)
            launch.assert_called_once_with(args=args)

    def test_unreadable_layout_requires_explicit_values_for_every_category(self):
        with patch("foxhole_stats.gui_review.recognize_journal", side_effect=NeedsReview("Разметка")):
            result = read_for_review(None)
        self.assertEqual([field.category for field in result.fields], list(Category))
        self.assertTrue(all(field.needs_review and field.reason == "Разметка" for field in result.fields))
