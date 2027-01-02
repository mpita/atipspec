"""What a comparison with real clients says: positive, negative or insufficient. The rule was written before any run.

Each pair is the same request without the change and with it, and each side went well or it did not. ``improves`` counts the pairs
that only went well with the change, and ``worsens`` the ones that only went well without it. The rest are the same on both sides.

* positive: many more improve than worsen. It takes 5 to 0, 7 to 1, 9 to 2 or 10 to 3: with a change that does nothing, chance
  gives that in less than 1 of 20 trials (a one-sided sign test).
* negative: there was room to improve (MARGIN failed without the change), there are CASES pairs or more, and those that improve
  are at most one more than those that worsen.
* insufficient: all the rest. It is neither a failure nor a success: more cases are needed, or harder ones.
"""

from __future__ import annotations

from dataclasses import dataclass
from math import comb

CASES = 16  # fewer pairs than these never say that something does not work
MARGIN = 5  # of the pairs without the change that have to fail, or there was nothing to improve
CHANCE = 0.05

POSITIVE, NEGATIVE, INSUFFICIENT = "positive", "negative", "insufficient"


@dataclass(frozen=True)
class Verdict:
    result: str
    why: str
    improves: int
    worsens: int
    same_right: int
    same_wrong: int

    @property
    def pairs(self):
        return self.improves + self.worsens + self.same_right + self.same_wrong

    def __str__(self):
        return (f"{self.result}: {self.why}\n  {self.pairs} pairs: {self.improves} improve, {self.worsens} worsen, "
                f"{self.same_right} right in both, {self.same_wrong} wrong in both")


def by_chance(improves, worsens):
    """How often a change that does nothing would improve at least this many of the pairs that are not the same."""
    differ = improves + worsens
    return sum(comb(differ, n) for n in range(improves, differ + 1)) / 2**differ


def judge(improves, worsens, same_right=0, same_wrong=0):
    failed, pairs = improves + same_wrong, improves + worsens + same_right + same_wrong
    if by_chance(improves, worsens) < CHANCE:
        result, why = POSITIVE, "many more improve than worsen"
    elif failed < MARGIN:
        result, why = INSUFFICIENT, f"without the change only {failed} failed, and it takes {MARGIN}: look for harder cases"
    elif improves - worsens > 1:
        result, why = INSUFFICIENT, "more improve than worsen, and chance could do it: add cases"
    elif pairs < CASES:
        result, why = INSUFFICIENT, f"{pairs} pairs are too few to say that it does not work, and it takes {CASES}: add cases"
    else:
        result, why = NEGATIVE, "there was room to improve, and it does not"
    if result == INSUFFICIENT and by_chance(worsens, improves) < CHANCE:
        why += ". Many more worsen than improve: look at it before adding anything"
    return Verdict(result, why, improves, worsens, same_right, same_wrong)


def compare(pairs):
    """``pairs``: for each case, whether it went well without the change and with it."""
    pairs = [(bool(before), bool(after)) for before, after in pairs]
    return judge(pairs.count((False, True)), pairs.count((True, False)), pairs.count((True, True)), pairs.count((False, False)))
