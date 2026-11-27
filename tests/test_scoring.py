"""Unit tests for Gap Scout scoring (stdlib unittest, no dependencies).

Run: python3 -m unittest discover -s tests
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from scoring import extract_deadline, extract_prize, score_text  # noqa: E402


class TestExtractPrize(unittest.TestCase):
    def test_plain_dollars(self):
        self.assertEqual(extract_prize("Total prize pool of $7,250 for winners"), 7250.0)

    def test_k_suffix(self):
        self.assertEqual(extract_prize("Win up to $100k in prizes"), 100_000.0)

    def test_million_suffix(self):
        self.assertEqual(extract_prize("A $1.5M prize pool"), 1_500_000.0)

    def test_no_money(self):
        self.assertEqual(extract_prize("A friendly community challenge"), 0.0)

    def test_aggregate_payout_is_not_the_prize(self):
        text = ("We have paid out $10,000,000 to winners so far. "
                "This week's bounty: $250 for the best write-up.")
        self.assertEqual(extract_prize(text), 250.0)

    def test_aggregate_only_means_no_prize(self):
        text = "Our community has won over $2,000,000 in total paid prizes."
        self.assertEqual(extract_prize(text), 0.0)

    def test_anchored_beats_larger_unanchored(self):
        text = ("Tickets to the gala cost $5,000 a table. "
                "The challenge prize pool is $7,250.")
        self.assertEqual(extract_prize(text), 7250.0)

    def test_paid_to_date_is_aggregate(self):
        text = ("Meta has paid roughly $1.2 million in bug bounties so far. "
                "A $300,000 award went to a pre-launch flaw.")
        self.assertEqual(extract_prize(text), 300_000.0)

    def test_credits_are_not_a_cash_prize(self):
        text = "A program-wide pool of more than $9M in credits from partners."
        self.assertEqual(extract_prize(text), 0.0)


class TestExtractDeadline(unittest.TestCase):
    def test_iso_date(self):
        self.assertEqual(extract_deadline("Submissions close 2026-12-11 at noon"), "2026-12-11")

    def test_month_name_near_keyword(self):
        self.assertEqual(
            extract_deadline("Deadline: December 8, 2026 (midnight ET)"), "2026-12-08")

    def test_no_date(self):
        self.assertEqual(extract_deadline("No dates mentioned here"), "")


class TestScoreText(unittest.TestCase):
    def test_value_formula(self):
        s = score_text("Prize pool $10,000. Free to enter, no entry fee.", verified=True)
        self.assertGreater(s.prize_usd, 0)
        self.assertAlmostEqual(s.value, s.prize_usd * s.probability / s.effort, places=1)

    def test_unverified_scores_lower_probability(self):
        text = "Prize pool $10,000."
        self.assertLess(score_text(text, verified=False).probability,
                        score_text(text, verified=True).probability)

    def test_probability_bounds(self):
        s = score_text("free to enter no entry fee anyone can open to all beginner", verified=True)
        self.assertLessEqual(s.probability, 0.85)
        self.assertGreaterEqual(s.probability, 0.03)

    def test_past_deadline_dropped(self):
        s = score_text("Prize pool $5,000. Deadline: January 5, 2026.", verified=True)
        self.assertEqual(s.deadline, "")

    def test_future_deadline_kept(self):
        s = score_text("Prize pool $5,000. Deadline: December 8, 2027.", verified=True)
        self.assertEqual(s.deadline, "2027-12-08")


if __name__ == "__main__":
    unittest.main()
