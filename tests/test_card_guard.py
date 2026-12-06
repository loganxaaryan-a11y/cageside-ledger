"""Tests for the nonpublishing card guard; no network or production fixtures."""
import unittest
from pathlib import Path
import importlib.util


SRC = Path(__file__).resolve().parents[1] / "research" / "card_guard.py"
spec = importlib.util.spec_from_file_location("card_guard", SRC)
guard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(guard)


def bout(a, b, rounds="3"):
    return {"fighter_a": a, "fighter_b": b, "scheduled_rounds": rounds}


def observation(bouts):
    return {
        "event_id": "ufc-test-20261205",
        "observed_at": "2026-12-04T20:00:00+00:00",
        "first_bout_at": "2026-12-05T15:00:00+00:00",
        "source_url": "https://www.ufc.com/event/test",
        "bouts": bouts,
    }


class CardGuardTests(unittest.TestCase):
    def test_identical_pairings(self):
        saved = [bout("A One", "B Two")]
        result = guard.compare(saved, observation([bout("B Two", "A One")]))
        self.assertEqual(result["status"], "pairings_match")
        self.assertFalse(result["publishable"])

    def test_equal_count_swap_not_missed(self):
        saved = [bout("A One", "B Two"), bout("C Three", "D Four")]
        current = [bout("A One", "E Five"), bout("C Three", "D Four")]
        result = guard.compare(saved, observation(current))
        self.assertEqual((result["saved_count"], result["observed_count"]), (2, 2))
        self.assertEqual(len(result["added"]), 1)
        self.assertEqual(len(result["removed_unconfirmed"]), 1)
        self.assertEqual(result["status"], "review_required")

    def test_order_change(self):
        saved = [bout("A One", "B Two"), bout("C Three", "D Four")]
        result = guard.compare(saved, observation(list(reversed(saved))))
        self.assertEqual(len(result["order_changes"]), 2)

    def test_round_conflict(self):
        result = guard.compare([bout("A One", "B Two", "3")],
                               observation([bout("A One", "B Two", "5")]))
        self.assertEqual(result["rounds_to_verify"][0]["saved"], "3")

    def test_missing_fight_is_not_cancelled(self):
        result = guard.compare([bout("A One", "B Two"), bout("C Three", "D Four")],
                               observation([bout("A One", "B Two")]))
        self.assertEqual(len(result["removed_unconfirmed"]), 1)
        self.assertNotIn("cancellations", result)

    def test_refuse_missing_empty_and_duplicate(self):
        with self.assertRaises(ValueError):
            guard.compare([bout("A One", "B Two")], observation([]))
        with self.assertRaises(ValueError):
            guard.compare([bout("A One", "B Two")],
                          observation([bout("A One", "B Two"), bout("B Two", "A One")]))
        with self.assertRaises(ValueError):
            guard.compare([bout("A One", "B Two")], {"bouts": [bout("A One", "B Two")]})


if __name__ == "__main__":
    unittest.main()
