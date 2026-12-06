from fractions import Fraction
from typing import Dict, List, NamedTuple, Optional, Set, Tuple

from .model import LINE_KEYS, Activity, Finding, Year
from .rules import APART, STANDARD, cents, fmt, ratios, round_to, special_allowance, status_pair

ZERO = Fraction(0)
Pair = Tuple[Fraction, Fraction]


class Calc(NamedTuple):
    lines: Dict[str, Fraction]
    pair: Optional[Pair]
    inputs: Dict[str, Fraction]
    released: Dict[str, Fraction]
    loss: Dict[str, Fraction]
    part6: Dict[str, Pair]
    part7: Dict[str, Pair]
    part8: Dict[str, Pair]
    part9: Dict[str, Dict[str, Tuple[Fraction, Fraction, Fraction]]]
    unallowed: Fraction


def releases(a: Activity) -> bool:
    d = a.disposed
    return d is not None and d.entire and d.fully_taxable and not d.related_party


def related(a: Activity) -> bool:
    d = a.disposed
    return d is not None and d.entire and d.fully_taxable and d.related_party


def overall(a: Activity) -> Fraction:
    return a.income - a.loss - a.prior


def compute(y: Year) -> Calc:
    released = {a.id: -overall(a) for a in y.activities if releases(a) and overall(a) < 0}
    live = [a for a in y.activities if a.id not in released]
    inputs: Dict[str, Fraction] = {}
    for tag, kind in (("1", "rental_active"), ("2", "other")):
        rows = [a for a in live if a.kind == kind]
        inputs[tag + "a"] = sum((a.income for a in rows), ZERO)
        inputs[tag + "b"] = sum((a.loss for a in rows), ZERO)
        inputs[tag + "c"] = sum((a.prior for a in rows), ZERO)
    line1d = inputs["1a"] - inputs["1b"] - inputs["1c"]
    line2d = inputs["2a"] - inputs["2b"] - inputs["2c"]
    line3 = line1d + line2d
    lines = {"1d": line1d, "2d": line2d, "3": line3}
    pair = status_pair(y.status, y.apart)
    line9 = ZERO
    if line3 < 0:
        if pair is not None:
            line4 = min(max(-line1d, ZERO), -line3)
            line6, line7, line8 = special_allowance(y.magi, pair)
            inputs["6"], inputs["7"] = line6, line7
            line9 = min(line4, line8)
            lines["4"], lines["8"] = line4, line8
        lines["9"] = line9
        lines["10"] = inputs["1a"] + inputs["2a"]
        lines["11"] = line9 + lines["10"]
    unallowed = -line3 - line9 if line3 < 0 else ZERO
    loss = {a.id: -overall(a) for a in live if overall(a) < 0} if line3 < 0 else {}
    part6: Dict[str, Pair] = {}
    rent = [a.id for a in live if a.kind == "rental_active" and a.id in loss]
    if line9 > 0 and rent:
        for i, r in zip(rent, ratios([loss[i] for i in rent], y.places)):
            part6[i] = (r, r * line9 if y.places is None else cents(r * line9))
    part7: Dict[str, Pair] = {}
    if unallowed > 0:
        base = [loss[i] - part6[i][1] if i in part6 else loss[i] for i in loss]
        for i, r, b in zip(loss, ratios(base, y.places), base):
            if b > 0:
                part7[i] = (r, cents(r * unallowed))
    part8 = {i: (part7[i][1] if i in part7 else ZERO, loss[i] - (part7[i][1] if i in part7 else ZERO)) for i in loss}
    part9: Dict[str, Dict[str, Tuple[Fraction, Fraction, Fraction]]] = {}
    for a in live:
        rows = [f for f in a.forms if f.loss > 0]
        if a.id in loss and len(rows) >= 2:
            un = part8[a.id][0]
            part9[a.id] = {f.name: (r, cents(r * un), f.loss - cents(r * un)) for f, r in zip(rows, ratios([f.loss for f in rows], y.places))}
    return Calc(lines, pair, inputs, released, loss, part6, part7, part8, part9, unallowed)


def compare(out: List[Finding], year: int, check: str, exp: str, got: Optional[str], same: bool) -> None:
    if got is None:
        out.append(Finding(year, check, "info", exp + " (not stated)"))
    else:
        out.append(Finding(year, check, "info" if same else "error", "%s vs stated %s" % (exp, got)))


def ratio_ok(r: Fraction, stated: Fraction, places: Optional[int]) -> bool:
    if places is not None:
        return round_to(r, places) == stated
    n = 0
    while (stated * 10 ** n).denominator != 1:
        n += 1
    return round_to(r, n) == stated


def blamed(y: Year, c: Calc, out: List[Finding]) -> Set[str]:
    """Stated lines 8 or 9 that fit the other filing-status pair (or Part II when it must be skipped)."""
    names: Set[str] = set()
    st = y.stated.lines
    if c.pair is None:
        if st.get("9", ZERO) != 0:
            out.append(Finding(y.year, "filing-status", "error", "line 9 0.00 vs stated %s; mfs who lived together at any time skip Part II" % fmt(st["9"])))
            names.add("9")
        return names
    if "4" not in c.lines:
        return names
    for alt in (STANDARD, APART):
        if alt == c.pair:
            continue
        line8 = special_allowance(y.magi, alt)[2]
        for key, value in (("8", line8), ("9", min(c.lines["4"], line8))):
            if key in st and st[key] == value and st[key] != c.lines[key] and key not in names:
                names.add(key)
                out.append(Finding(y.year, "filing-status", "error", "line %s %s vs stated %s, which fits the %s/%s pair, not %s/%s for %s" % (
                    key, fmt(c.lines[key]), fmt(st[key]), fmt(alt[0], 0), fmt(alt[1], 0), fmt(c.pair[0], 0), fmt(c.pair[1], 0), y.status)))
    return names


def filing_findings(y: Year, c: Calc, out: List[Finding]) -> Set[str]:
    if c.pair is None:
        out.append(Finding(y.year, "filing-status", "info", "mfs lived together: Part II skipped, line 9 0.00"))
    else:
        extra = ", line 6 %s, line 7 %s" % (fmt(c.inputs["6"]), fmt(c.inputs["7"])) if "6" in c.inputs else ""
        out.append(Finding(y.year, "filing-status", "info", "%s%s: line 5 %s, line 8 cap %s%s" % (
            y.status, " lived apart" if y.status == "mfs" else "", fmt(c.pair[0]), fmt(c.pair[1]), extra)))
    return blamed(y, c, out)


def line_findings(y: Year, c: Calc, skip: Set[str], out: List[Finding]) -> None:
    n = c.inputs
    out.append(Finding(y.year, "lines", "info", "inputs 1a %s, 1b %s, 1c %s, 2a %s, 2b %s, 2c %s" % tuple(fmt(n[k]) for k in ("1a", "1b", "1c", "2a", "2b", "2c"))))
    if c.lines["3"] >= 0:
        out.append(Finding(y.year, "lines", "info", "line 3 is not a loss: all losses are allowed"))
    for key in LINE_KEYS:
        got = y.stated.lines.get(key)
        if key in c.lines and key not in skip:
            compare(out, y.year, "lines", "line %s %s" % (key, fmt(c.lines[key])), None if got is None else fmt(got), got == c.lines[key])
        elif key not in c.lines and got is not None:
            out.append(Finding(y.year, "lines", "warn", "line %s is not used here; stated %s" % (key, fmt(got))))


def total_finding(y: Year, label: str, ratio_list: List[Fraction], total: Fraction, expected: Fraction, out: List[Finding]) -> None:
    pl = y.places if y.places is not None else 2
    ratio_sum = sum(ratio_list, ZERO)
    bad = ratio_sum != 1 if y.places is not None else total != expected
    text = "%s total %s vs expected %s, ratios total %s" % (label, fmt(total), fmt(expected), fmt(ratio_sum, pl))
    if total != expected:
        text += ", residue %s" % fmt(expected - total)
    out.append(Finding(y.year, "allocation", "warn" if bad else "info", text))


def allocation_findings(y: Year, c: Calc, out: List[Finding]) -> None:
    pl = y.places if y.places is not None else 6
    acts = {a.id: a for a in y.activities}
    st = y.stated
    for i in c.part6:
        r, allow = c.part6[i]
        got = st.part6.get(i)
        same = got is not None and ratio_ok(r, got[0], y.places) and cents(allow) == got[1]
        compare(out, y.year, "allocation", "part6 %s ratio %s allowance %s" % (i, fmt(r, pl), fmt(allow)),
                None if got is None else "ratio %s allowance %s" % (fmt(got[0], pl), fmt(got[1])), same)
    if c.part6:
        total_finding(y, "part6 allowance", [v[0] for v in c.part6.values()], sum((cents(v[1]) for v in c.part6.values()), ZERO), c.lines["9"], out)
    for i in c.part7:
        r, un = c.part7[i]
        got = st.part7.get(i)
        same = got is not None and ratio_ok(r, got[0], y.places) and un == got[1]
        compare(out, y.year, "allocation", "part7 %s ratio %s unallowed %s" % (i, fmt(r, pl), fmt(un)),
                None if got is None else "ratio %s unallowed %s" % (fmt(got[0], pl), fmt(got[1])), same)
    if c.part7:
        total_finding(y, "part7 unallowed", [v[0] for v in c.part7.values()], sum((v[1] for v in c.part7.values()), ZERO), c.unallowed, out)
    for i in c.part8:
        un, allowed = c.part8[i]
        got = st.part8.get(i)
        if related(acts[i]) and got is not None and got[0] == 0 and un > 0:
            continue
        compare(out, y.year, "allocation", "part8 %s unallowed %s allowed %s" % (i, fmt(un), fmt(allowed)),
                None if got is None else "unallowed %s allowed %s" % (fmt(got[0]), fmt(got[1])), got == (un, allowed))
    for i in c.part9:
        forms = c.part9[i]
        for f in forms:
            r, un, allowed = forms[f]
            got = st.part9.get(i, {}).get(f)
            compare(out, y.year, "allocation", "part9 %s %s ratio %s unallowed %s allowed %s" % (i, f, fmt(r, pl), fmt(un), fmt(allowed)),
                    None if got is None else "unallowed %s allowed %s" % (fmt(got[0]), fmt(got[1])), got == (un, allowed))
        ratio_list = [v[0] for v in forms.values()]
        if sum(ratio_list, ZERO) != 1 or sum((v[1] for v in forms.values()), ZERO) != c.part8[i][0]:
            total_finding(y, "part9 %s unallowed" % i, ratio_list, sum((v[1] for v in forms.values()), ZERO), c.part8[i][0], out)


def carry_findings(prev: Year, pc: Calc, y: Year, out: List[Finding]) -> None:
    here = {a.id for a in y.activities}
    before = {a.id for a in prev.activities}
    for a in y.activities:
        if a.id in pc.released:
            out.append(Finding(y.year, "disposition", "error", "%s was released in %d; the worksheet must not carry it forward" % (a.id, prev.year)))
        elif a.id not in before:
            if a.prior > 0:
                out.append(Finding(y.year, "carryforward", "error", "%s prior_unallowed %s vs no activity %s in %d" % (a.id, fmt(a.prior), a.id, prev.year)))
        else:
            exp = pc.part8[a.id][0] if a.id in pc.part8 else ZERO
            if exp > 0 or a.prior > 0:
                text = "%s prior-year unallowed %s vs prior_unallowed %s" % (a.id, fmt(exp), fmt(a.prior))
                if exp != a.prior:
                    text += " (gap %s)" % fmt(abs(exp - a.prior))
                out.append(Finding(y.year, "carryforward", "info" if exp == a.prior else "error", text))
    for i, (un, _) in pc.part8.items():
        if un > 0 and i not in here:
            out.append(Finding(y.year, "carryforward", "error", "%s prior-year unallowed %s vs no activity %s in %d" % (i, fmt(un), i, y.year)))


def disposition_findings(y: Year, c: Calc, out: List[Finding]) -> None:
    for a in y.activities:
        if a.disposed is None:
            continue
        got8 = y.stated.part8.get(a.id)
        if a.id in c.released:
            out.append(Finding(y.year, "disposition", "info", "%s released (entire, fully taxable, unrelated): loss %s allowed in full, left out of the worksheet" % (a.id, fmt(c.released[a.id]))))
            bad = a.id in y.stated.part6 or a.id in y.stated.part7 or a.id in y.stated.part9
            if got8 is not None and got8 != (ZERO, c.released[a.id]):
                bad = True
            if bad:
                out.append(Finding(y.year, "disposition", "error", "%s released: Parts VI to IX must not list it, part8 must show unallowed 0.00 allowed %s" % (a.id, fmt(c.released[a.id]))))
        elif related(a):
            un = c.part8[a.id][0] if a.id in c.part8 else ZERO
            out.append(Finding(y.year, "disposition", "info", "%s sold to a related party: losses stay suspended, unallowed %s" % (a.id, fmt(un))))
            if got8 is not None and got8[0] == 0 and un > 0:
                out.append(Finding(y.year, "disposition", "error", "%s unallowed %s vs stated %s: a related party sale does not release the loss" % (a.id, fmt(un), fmt(got8[0]))))
        elif releases(a):
            out.append(Finding(y.year, "disposition", "info", "%s overall gain %s: stays on the worksheet" % (a.id, fmt(overall(a)))))
        else:
            out.append(Finding(y.year, "disposition", "info", "%s is not an entire, fully taxable disposition: losses stay suspended" % a.id))


def evaluate(years: List[Year]) -> List[Finding]:
    out: List[Finding] = []
    prev: Optional[Tuple[Year, Calc]] = None
    for y in years:
        c = compute(y)
        skip = filing_findings(y, c, out)
        line_findings(y, c, skip, out)
        allocation_findings(y, c, out)
        if prev is not None:
            carry_findings(prev[0], prev[1], y, out)
        disposition_findings(y, c, out)
        prev = (y, c)
    return out
