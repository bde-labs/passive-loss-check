import contextlib
import io
import json
import os
import unittest
from fractions import Fraction
from typing import Any, Dict, List

from passive_loss_check.checks import compute, evaluate
from passive_loss_check.cli import main
from passive_loss_check.model import InputError, load_worksheet
from passive_loss_check.rules import fmt

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def act(i: str, kind: str = "other", inc: str = "0.00", loss: str = "0.00", prior: str = "0.00", **more: Any) -> Dict[str, Any]:
    o: Dict[str, Any] = {"id": i, "kind": kind, "net_income": inc, "net_loss": loss, "prior_unallowed": prior}
    o.update(more)
    return o


def year(acts: List[Dict[str, Any]], magi: str = "100000.00", status: str = "single", places: Any = "exact", y: int = 2025, **more: Any) -> Dict[str, Any]:
    o: Dict[str, Any] = {"year": y, "filing_status": status, "magi": magi, "ratio_places": places, "activities": acts}
    o.update(more)
    return o


def synthetic(places: Any = "exact", y: int = 2025, **more: Any) -> Dict[str, Any]:
    acts = [act("A", "rental_active", loss="15000.00", prior="3000.00"), act("B", "rental_active", loss="9000.00"), act("C", "rental_active", inc="2000.00"),
            act("D", "other", loss="6000.00"), act("E", "other", inc="1500.00")]
    return year(acts, "123457.00", places=places, y=y, **more)


def load(years: List[Dict[str, Any]]) -> Any:
    return load_worksheet(json.dumps({"years": years}).encode("utf-8"))


def lines(years: List[Dict[str, Any]]) -> List[str]:
    return [f.line("x") for f in evaluate(load(years))]


def first(y: Dict[str, Any]) -> Any:
    return compute(load([y])[0])


def has(out: List[str], text: str) -> bool:
    return any(text in x for x in out)


def run(args: List[str]) -> List[Any]:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = main(args)
    return [code, out.getvalue(), err.getvalue()]


def money(x: Fraction) -> str:
    return fmt(x)


class PassiveLossTests(unittest.TestCase):
    def test_irs_examples(self) -> None:
        c = first(year([act("R", "rental_active", loss="42000.00")], "100000.00"))
        self.assertEqual((money(c.lines["4"]), money(c.lines["8"]), money(c.lines["9"])), ("42000.00", "25000.00", "25000.00"))
        c = first(year([act("R", "rental_active", loss="3000.00"), act("O", "other", inc="100.00")]))
        self.assertEqual(money(c.lines["4"]), "2900.00")
        c = first(year([act("R", "rental_active", loss="31000.00")], "120000.00"))
        self.assertEqual((money(c.lines["9"]), money(c.unallowed)), ("15000.00", "16000.00"))
        c = first(year([act("T1", loss="9000.00"), act("T2", loss="16000.00"), act("T3", inc="4000.00")]))
        self.assertEqual((money(c.unallowed), money(c.part7["T1"][1]), money(c.part7["T2"][1])), ("21000.00", "7560.00", "13440.00"))
        forms = [{"form": "SchE", "loss": "1000.00", "income": "0.00"}, {"form": "SchC", "loss": "3000.00", "income": "0.00"}]
        c = first(year([act("X", loss="4000.00", forms=forms), act("Y", inc="870.00")]))
        self.assertEqual(money(c.lines["3"]), "-3130.00")
        got = {k: (money(v[1]), money(v[2])) for k, v in c.part9["X"].items()}
        self.assertEqual(got, {"SchE": ("782.50", "217.50"), "SchC": ("2347.50", "652.50")})

    def test_special_allowance_edges(self) -> None:
        for magi, want in (("123457.00", "13271.50"), ("149999.00", "0.50"), ("150000.00", "0.00"), ("-5000.00", "25000.00")):
            c = first(year([act("R", "rental_active", loss="40000.00")], magi))
            self.assertEqual(money(c.lines["9"]), want, magi)

    def test_filing_status_pairs(self) -> None:
        apart = year([act("R", "rental_active", loss="40000.00")], "60000.00", "mfs", mfs_lived_apart_all_year=True)
        self.assertEqual(money(first(apart).lines["9"]), "7500.00")
        together = year([act("R", "rental_active", loss="40000.00")], "60000.00", "mfs", mfs_lived_apart_all_year=False)
        c = first(together)
        self.assertEqual((money(c.lines["9"]), "4" in c.lines, "8" in c.lines), ("0.00", False, False))
        apart["stated"] = {"lines": {"8": "25000.00"}}
        self.assertTrue(has(lines([apart]), "filing-status error: line 8 7500.00 vs stated 25000.00"))
        together["stated"] = {"lines": {"9": "12500.00"}}
        self.assertTrue(has(lines([together]), "filing-status error: line 9 0.00 vs stated 12500.00"))

    def test_exact(self) -> None:
        c = first(synthetic())
        self.assertEqual([money(c.lines[k]) for k in ("3", "9", "11")], ["-29500.00", "13271.50", "16771.50"])
        self.assertEqual({k: money(v[1]) for k, v in c.part7.items()}, {"A": "7528.63", "B": "3764.32", "D": "4935.55"})
        self.assertEqual(money(sum((v[1] for v in c.part7.values()), Fraction(0))), "16228.50")
        self.assertFalse(has(lines([synthetic()]), " warn: "))

    def test_two_places(self) -> None:
        c = first(synthetic(2))
        self.assertEqual(money(sum((v[1] for v in c.part7.values()), Fraction(0))), "16066.22")
        out = lines([synthetic(2)])
        self.assertTrue(has(out, "allocation warn: part7 unallowed total 16066.22 vs expected 16228.50, ratios total 0.99, residue 162.28"))

    def test_synthetic_four_places(self) -> None:
        c = first(synthetic(4))
        self.assertEqual(money(sum((v[1] for v in c.part7.values()), Fraction(0))), "16228.50")
        self.assertFalse(has(lines([synthetic(4)]), " warn: "))

    def test_carryforward_gap(self) -> None:
        two = synthetic()
        nxt = year([act("A", "rental_active", loss="1000.00", prior="7500.00"), act("B", "rental_active", loss="500.00", prior="3764.32"),
                    act("D", loss="100.00", prior="4935.55")], "123457.00", y=2026)
        out = lines([two, nxt])
        self.assertTrue(has(out, "2026 carryforward error: A prior-year unallowed 7528.63 vs prior_unallowed 7500.00 (gap 28.63)"))
        self.assertTrue(has(out, "2026 carryforward info: B prior-year unallowed 3764.32 vs prior_unallowed 3764.32"))
        nxt["activities"][0]["prior_unallowed"] = "7528.63"
        self.assertFalse(has(lines([two, nxt]), "carryforward error"))
        self.assertRaises(InputError, load, [two, year([act("A")], y=2027)])

    def test_disposition(self) -> None:
        sold = synthetic()
        sold["activities"][0]["disposed"] = {"entire": True, "fully_taxable": True, "related_party": False}
        c = first(sold)
        self.assertEqual(money(c.released["A"]), "18000.00")
        self.assertEqual((money(c.inputs["1b"]), money(c.inputs["1c"])), ("9000.00", "0.00"))
        self.assertNotIn("A", c.part8)
        rel = synthetic()
        rel["activities"][0]["disposed"] = {"entire": True, "fully_taxable": True, "related_party": True}
        self.assertEqual(first(rel).released, {})
        self.assertEqual(money(first(rel).part8["A"][0]), "7528.63")
        rel["stated"] = {"part8": {"A": {"unallowed": "0.00", "allowed": "18000.00"}}}
        self.assertTrue(has(lines([rel]), "disposition error: A unallowed 7528.63 vs stated 0.00: a related party sale does not release the loss"))
        nxt = year([act("A", loss="10.00")], y=2026)
        self.assertTrue(has(lines([sold, nxt]), "2026 disposition error: A was released in 2025; the worksheet must not carry it forward"))
        sold["stated"] = {"part8": {"A": {"unallowed": "1.00", "allowed": "17999.00"}}}
        self.assertTrue(has(lines([sold]), "disposition error: A released:"))

    def test_bad_input(self) -> None:
        bad = json.dumps({"years": [year([act("R", loss="10.50")])]}).replace('"10.50"', "10.5")
        self.assertRaises(InputError, load_worksheet, bad.encode("utf-8"))
        for broken in (year([act("R")], status="mfs"), year([act("R")], places=1), year([act("R")], places=True),
                       year([act("R", inc="1.00", loss="1.00")]), year([act("R"), act("R")]), year([act("R")], extra=1),
                       year([act("R")], stated={"part8": {"Q": {"unallowed": "0", "allowed": "0"}}}), year([act("R")], magi="1.005")):
            self.assertRaises(InputError, load, [broken])
        self.assertRaises(InputError, load_worksheet, b"[1]")
        self.assertRaises(InputError, load_worksheet, bytes([255]))

    def test_cli_and_samples(self) -> None:
        self.assertEqual(run([])[0:2], [2, ""])
        self.assertEqual(run(["--x"])[2], "error: expected one or more worksheet files" + chr(10))
        code, out, err = run([os.path.join(ROOT, "samples", "float.json")])
        self.assertEqual((code, out), (2, ""))
        self.assertTrue(err.endswith("a float literal is not allowed; use a decimal string" + chr(10)))
        self.assertEqual(run([os.path.join(ROOT, "samples", "missing.json")])[0], 2)
        for name, want in (("exact", 0), ("two_places", 0), ("sold", 0), ("carry", 1), ("related", 1), ("pair", 1)):
            code, out, err = run([os.path.join(ROOT, "samples", name + ".json")])
            self.assertEqual(code, want, name)
            self.assertTrue(all(32 <= ord(c) < 127 or c == chr(10) for c in out))


if __name__ == "__main__":
    unittest.main()
