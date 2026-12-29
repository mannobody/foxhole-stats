import unittest

from foxhole_stats.submissions import SubmissionIdentity, identify_player


class SubmissionTests(unittest.TestCase):
    def test_no_mentions_credits_sender(self):
        self.assertEqual(identify_player(10, []), SubmissionIdentity(10, 10))

    def test_mention_credits_player_and_preserves_sender(self):
        self.assertEqual(identify_player(10, [20]), SubmissionIdentity(10, 20))

    def test_repeated_mention_is_unambiguous(self):
        self.assertEqual(identify_player(10, [20, 20]), SubmissionIdentity(10, 20))

    def test_multiple_players_require_clarification(self):
        with self.assertRaises(ValueError):
            identify_player(10, [20, 30])
