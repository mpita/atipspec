"""The common part of the trials with real clients: what a result says, what is read of a conversation, and what is run."""

from __future__ import annotations

import unittest
from itertools import product
from math import comb

from scripts.trials.verdict import CASES, INSUFFICIENT, MARGIN, NEGATIVE, POSITIVE, by_chance, compare, judge


class Verdicts(unittest.TestCase):
    def test_the_table_of_the_plan_is_the_least_that_is_positive(self):
        for worsens, improves in enumerate((5, 7, 9, 10)):
            with self.subTest(f"{improves} to {worsens}"):
                self.assertEqual(judge(improves, worsens).result, POSITIVE)
                self.assertNotEqual(judge(improves - 1, worsens).result, POSITIVE)
                self.assertNotEqual(judge(improves, worsens + 1).result, POSITIVE)

    def test_a_negative_needs_room_and_cases(self):
        self.assertEqual(judge(0, 0, 11, 5).result, NEGATIVE)
        self.assertEqual(judge(0, 0, 12, 4).result, INSUFFICIENT, "only four failed without the change")
        self.assertEqual(judge(0, 0, 10, 5).result, INSUFFICIENT, "15 pairs")
        self.assertEqual(judge(3, 2, 6, 5).result, NEGATIVE, "one more that improves is nothing")
        self.assertEqual(judge(4, 2, 5, 5).result, INSUFFICIENT, "two more may be something")
        self.assertEqual(judge(1, 6, 5, 4).result, NEGATIVE)

    def test_nothing_to_improve_is_no_success_and_what_gets_worse_is_said(self):
        for right in (8, 16, 100):
            self.assertEqual(judge(0, 0, right, 0).result, INSUFFICIENT)
        self.assertEqual(judge(0, 0).result, INSUFFICIENT)
        worse = judge(0, 6, 10, 0)  # the rule calls it insufficient, as nothing failed before: it must not read as harmless
        self.assertEqual(worse.result, INSUFFICIENT)
        self.assertIn("Many more worsen", str(worse))

    def test_every_count_has_one_answer(self):
        for improves, worsens, right, wrong in product(range(0, 13), range(0, 13), (0, 4, 16), (0, 4, 5, 16)):
            said = judge(improves, worsens, right, wrong)
            self.assertEqual(said.result == POSITIVE, by_chance(improves, worsens) < 0.05)
            if said.result == NEGATIVE:
                self.assertTrue(said.pairs >= CASES and improves + wrong >= MARGIN and improves - worsens <= 1)

    def test_it_is_counted_from_the_pairs(self):
        said = compare([(False, True)] * 5 + [(True, True)] * 3 + [(False, False)] * 2)
        self.assertEqual((said.result, said.improves, said.worsens, said.same_right, said.same_wrong), (POSITIVE, 5, 0, 3, 2))

    def test_how_often_it_finds_what_is_there(self):
        """The numbers that the plan gives for 8, 16 and 24 pairs, when the failures go from a half to one in ten."""
        def positive(pairs, before, after):
            improves, worsens = before * (1 - after), (1 - before) * after
            return sum(comb(pairs, i) * comb(pairs - i, w) * improves**i * worsens**w * (1 - improves - worsens) ** (pairs - i - w)
                       for i in range(pairs + 1) for w in range(pairs - i + 1) if by_chance(i, w) < 0.05)

        for pairs, expected in ((8, 1 / 5), (16, 2 / 3), (24, 9 / 10)):
            self.assertAlmostEqual(positive(pairs, 0.5, 0.1), expected, delta=0.05)
        self.assertLess(positive(16, 0.5, 0.5), 1 / 25)


if __name__ == "__main__":
    unittest.main()
