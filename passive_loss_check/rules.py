"""Form 8582 arithmetic: 26 U.S.C. 469(i)(2), (3)(A), (5) and (j)(4); Form 8582 (2025) Parts I to IX."""
from fractions import Fraction
from typing import List, Optional, Tuple

STANDARD = (Fraction(150000), Fraction(25000))
APART = (Fraction(75000), Fraction(12500))


def round_to(x: Fraction, places: int) -> Fraction:
    """Round half up (away from zero) to a number of decimal places."""
    scale = 10 ** places
    n = abs(x) * scale
    q = (n * 2 + 1) // 2
    return Fraction(-q if x < 0 else q, scale)


def cents(x: Fraction) -> Fraction:
    return round_to(x, 2)


def fmt(x: Fraction, places: int = 2) -> str:
    r = round_to(x, places)
    n = abs(r) * 10 ** places
    text = ("%d" % n).rjust(places + 1, "0")
    point = len(text) - places
    return ("-" if r < 0 else "") + text[:point] + ("." + text[point:] if places else "")


def status_pair(status: str, apart: bool) -> Optional[Tuple[Fraction, Fraction]]:
    """Line 5 and the cap on line 8; None when Part II is skipped (mfs and lived together)."""
    if status == "mfs":
        return APART if apart else None
    return STANDARD


def special_allowance(magi: Fraction, pair: Tuple[Fraction, Fraction]) -> Tuple[Fraction, Fraction, Fraction]:
    """Lines 6, 7 and 8."""
    line6 = max(magi, Fraction(0))
    line7 = max(pair[0] - line6, Fraction(0))
    return line6, line7, min(line7 / 2, pair[1])


def ratios(amounts: List[Fraction], places: Optional[int]) -> List[Fraction]:
    """Each amount over the total, exact or rounded half up to places."""
    total = sum(amounts, Fraction(0))
    if total == 0:
        return [Fraction(0) for _ in amounts]
    out = [x / total for x in amounts]
    return out if places is None else [round_to(r, places) for r in out]
