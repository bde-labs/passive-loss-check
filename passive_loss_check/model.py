import json
import string
from fractions import Fraction
from typing import Any, Dict, List, NamedTuple, Optional, Tuple

MAX_BYTES = 1000000
STATUSES = ("single", "mfj", "hoh", "qss", "mfs")
KINDS = ("rental_active", "other")
LINE_KEYS = ("1d", "2d", "3", "4", "8", "9", "10", "11")


class InputError(Exception):
    pass


class Finding(NamedTuple):
    year: int
    check: str
    severity: str
    message: str

    def line(self, name: str) -> str:
        return "%s %d %s %s: %s" % (name, self.year, self.check, self.severity, self.message)


class Form(NamedTuple):
    name: str
    loss: Fraction
    income: Fraction


class Disposed(NamedTuple):
    entire: bool
    fully_taxable: bool
    related_party: bool


class Activity(NamedTuple):
    id: str
    kind: str
    income: Fraction
    loss: Fraction
    prior: Fraction
    forms: List[Form]
    disposed: Optional[Disposed]


class Stated(NamedTuple):
    lines: Dict[str, Fraction]
    part6: Dict[str, Tuple[Fraction, Fraction]]
    part7: Dict[str, Tuple[Fraction, Fraction]]
    part8: Dict[str, Tuple[Fraction, Fraction]]
    part9: Dict[str, Dict[str, Tuple[Fraction, Fraction]]]


class Year(NamedTuple):
    year: int
    status: str
    apart: bool
    magi: Fraction
    places: Optional[int]
    activities: List[Activity]
    stated: Stated


def _no_float(text: str) -> Any:
    raise InputError("a float literal is not allowed; use a decimal string")


def _no_const(text: str) -> Any:
    raise InputError("invalid JSON constant " + text)


def show(text: str) -> str:
    return "".join(c if 32 <= ord(c) < 127 else "?" for c in text)[:40]


def obj(x: Any, what: str, req: List[str], opt: List[str]) -> Dict[str, Any]:
    if not isinstance(x, dict):
        raise InputError("%s must be an object" % what)
    for k in x:
        if k not in req and k not in opt:
            raise InputError("%s: unknown key %s" % (what, show(str(k))))
    for k in req:
        if k not in x:
            raise InputError("%s: missing key %s" % (what, k))
    return x


def flag(x: Any, what: str) -> bool:
    if not isinstance(x, bool):
        raise InputError("%s must be true or false" % what)
    return x


def name(x: Any, what: str) -> str:
    ok = isinstance(x, str) and 1 <= len(x) <= 20 and all(c in string.ascii_letters + string.digits + "_-." for c in x)
    if not ok:
        raise InputError("%s must be 1 to 20 letters, digits, - _ or ." % what)
    return str(x)


def digits(x: str, places: int) -> bool:
    parts = x.split(".")
    return 1 <= len(parts) <= 2 and all(p != "" and all(c in string.digits for c in p) for p in parts) and len(parts[0]) <= 12 and (len(parts) == 1 or len(parts[1]) <= places)


def money(x: Any, what: str, signed: bool = False) -> Fraction:
    if not isinstance(x, str):
        raise InputError("%s must be a decimal string" % what)
    body = x[1:] if signed and x.startswith("-") else x
    if not digits(body, 2):
        raise InputError("%s must be a %sdecimal string with at most 2 decimals" % (what, "" if signed else "non-negative "))
    return Fraction(x)


def ratio(x: Any, what: str) -> Fraction:
    if not isinstance(x, str) or not digits(x, 8) or Fraction(x) > 1:
        raise InputError("%s must be a decimal string from 0 to 1 with at most 8 decimals" % what)
    return Fraction(x)


def pair(x: Any, what: str, first: str, second: str, kind: Any) -> Tuple[Fraction, Fraction]:
    o = obj(x, what, [first, second], [])
    return (kind(o[first], what + "." + first), kind(o[second], what + "." + second))


def keyed(x: Any, what: str, ids: List[str]) -> Dict[str, Any]:
    if not isinstance(x, dict):
        raise InputError("%s must be an object keyed by activity id" % what)
    for k in x:
        if k not in ids:
            raise InputError("%s: unknown activity %s" % (what, show(str(k))))
    return x


def ratio_or_money(x: Any, what: str) -> Fraction:
    return ratio(x, what) if what.endswith("ratio") else money(x, what)


def parse_stated(x: Any, acts: List[Activity]) -> Stated:
    o = obj(x, "stated", [], ["lines", "part6", "part7", "part8", "part9"])
    ids = [a.id for a in acts]
    ln = obj(o.get("lines", {}), "stated.lines", [], list(LINE_KEYS))
    lines = {k: money(v, "stated.lines." + k, k in ("1d", "2d", "3")) for k, v in ln.items()}
    p6 = {k: pair(v, "stated.part6." + k, "ratio", "allowance", ratio_or_money)
          for k, v in keyed(o.get("part6", {}), "stated.part6", ids).items()}
    p7 = {k: pair(v, "stated.part7." + k, "ratio", "unallowed", ratio_or_money)
          for k, v in keyed(o.get("part7", {}), "stated.part7", ids).items()}
    p8 = {k: pair(v, "stated.part8." + k, "unallowed", "allowed", money) for k, v in keyed(o.get("part8", {}), "stated.part8", ids).items()}
    p9: Dict[str, Dict[str, Tuple[Fraction, Fraction]]] = {}
    for k, v in keyed(o.get("part9", {}), "stated.part9", ids).items():
        forms = [f.name for a in acts if a.id == k for f in a.forms]
        inner = keyed(v, "stated.part9." + k, forms)
        p9[k] = {f: pair(w, "stated.part9.%s.%s" % (k, f), "unallowed", "allowed", money) for f, w in inner.items()}
    return Stated(lines, p6, p7, p8, p9)


def parse_form(x: Any, what: str) -> Form:
    o = obj(x, what, ["form", "loss", "income"], [])
    return Form(name(o["form"], what + ".form"), money(o["loss"], what + ".loss"), money(o["income"], what + ".income"))


def parse_activity(x: Any, what: str) -> Activity:
    o = obj(x, what, ["id", "kind", "net_income", "net_loss", "prior_unallowed"], ["forms", "disposed"])
    kind = o["kind"]
    if not isinstance(kind, str) or kind not in KINDS:
        raise InputError("%s.kind must be one of %s" % (what, ", ".join(KINDS)))
    income, loss, prior = money(o["net_income"], what + ".net_income"), money(o["net_loss"], what + ".net_loss"), money(o["prior_unallowed"], what + ".prior_unallowed")
    if income > 0 and loss > 0:
        raise InputError("%s: net_income and net_loss cannot both be above 0" % what)
    forms: List[Form] = []
    if "forms" in o:
        rows = o["forms"]
        if not isinstance(rows, list) or not 2 <= len(rows) <= 10:
            raise InputError("%s.forms must list 2 to 10 forms" % what)
        forms = [parse_form(r, what + ".forms entry") for r in rows]
        if len({f.name for f in forms}) != len(forms):
            raise InputError("%s.forms: form names must be unique" % what)
        if prior > 0 or sum(f.loss for f in forms) - sum(f.income for f in forms) != loss - income:
            raise InputError("%s.forms must add up to the activity and prior_unallowed must be 0" % what)
    disposed: Optional[Disposed] = None
    if "disposed" in o:
        d = obj(o["disposed"], what + ".disposed", ["entire", "fully_taxable", "related_party"], [])
        disposed = Disposed(flag(d["entire"], what + ".disposed.entire"), flag(d["fully_taxable"], what + ".disposed.fully_taxable"),
                            flag(d["related_party"], what + ".disposed.related_party"))
    return Activity(name(o["id"], what + ".id"), kind, income, loss, prior, forms, disposed)


def parse_year(x: Any, i: int) -> Year:
    what = "years[%d]" % i
    o = obj(x, what, ["year", "filing_status", "magi", "ratio_places", "activities"], ["mfs_lived_apart_all_year", "stated"])
    year = o["year"]
    if isinstance(year, bool) or not isinstance(year, int) or not 2000 <= year <= 2100:
        raise InputError("%s.year must be a whole year from 2000 to 2100" % what)
    status = o["filing_status"]
    if not isinstance(status, str) or status not in STATUSES:
        raise InputError("%s.filing_status must be one of %s" % (what, ", ".join(STATUSES)))
    if (status == "mfs") != ("mfs_lived_apart_all_year" in o):
        raise InputError("%s.mfs_lived_apart_all_year is required for mfs and only allowed for mfs" % what)
    apart = flag(o["mfs_lived_apart_all_year"], what + ".mfs_lived_apart_all_year") if status == "mfs" else False
    places = o["ratio_places"]
    if places == "exact":
        places = None
    elif isinstance(places, bool) or not isinstance(places, int) or not 2 <= places <= 8:
        raise InputError("%s.ratio_places must be a whole number from 2 to 8 or exact" % what)
    rows = o["activities"]
    if not isinstance(rows, list) or not 1 <= len(rows) <= 50:
        raise InputError("%s.activities must list 1 to 50 activities" % what)
    acts = [parse_activity(r, what + ".activities[%d]" % k) for k, r in enumerate(rows)]
    if len({a.id for a in acts}) != len(acts):
        raise InputError("%s: activity ids must be unique" % what)
    return Year(year, status, apart, money(o["magi"], what + ".magi", True), places, acts, parse_stated(o.get("stated", {}), acts))


def load_worksheet(data: bytes) -> List[Year]:
    if len(data) > MAX_BYTES:
        raise InputError("file is larger than %d bytes" % MAX_BYTES)
    try:
        raw = json.loads(data.decode("utf-8"), parse_float=_no_float, parse_constant=_no_const)
    except (UnicodeDecodeError, ValueError, RecursionError):
        raise InputError("not valid UTF-8 JSON")
    o = obj(raw, "worksheet", ["years"], [])
    rows = o["years"]
    if not isinstance(rows, list) or not 1 <= len(rows) <= 10:
        raise InputError("years must list 1 to 10 years")
    years = [parse_year(r, i) for i, r in enumerate(rows)]
    for a, b in zip(years, years[1:]):
        if b.year != a.year + 1:
            raise InputError("years must be consecutive and ascending")
    return years
