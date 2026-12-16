"""Rule-based parsers for known receipt layouts.

All parsers take the output of `pdftotext -layout`. Layout matters: item lines
start at the margin, quantity and discount lines are indented below the item
they belong to.
"""
from __future__ import annotations

import re
from datetime import datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from .model import Adjustment, Discount, Line, ParsedReceipt

TZ = ZoneInfo("Europe/Stockholm")
MONEY = r"-?\s?\d{1,3}(?:[  ]?\d{3})*[.,]\d{2}"


class ParseError(ValueError):
    pass


def money(s: str) -> Decimal:
    return Decimal(s.replace(" ", "").replace(" ", "").replace(",", "."))


def _dt(date: str, time: str) -> datetime:
    fmt = "%Y-%m-%d %H:%M:%S" if time.count(":") == 2 else "%Y-%m-%d %H:%M"
    return datetime.strptime(f"{date} {time}", fmt).replace(tzinfo=TZ)


def _search(pattern: str, text: str, what: str, flags=0) -> re.Match:
    m = re.search(pattern, text, flags)
    if not m:
        raise ParseError(f"could not find {what}")
    return m


def _index(lines: list[str], pred, what: str) -> int:
    for i, l in enumerate(lines):
        if pred(l):
            return i
    raise ParseError(f"could not find {what}")


def _unit(u: str | None) -> str:
    return "kg" if u and u.upper() == "KG" else "st"


def detect(text: str) -> str | None:
    if "Beskrivning" in text and "Art. nr." in text:
        return "ica_kivra"
    if "Beskrivning" in text and "Artikelnummer" in text:
        return "ica_v2"
    if re.search(r"Nr: \d+-\d+-\d+", text) and "Tid:" in text:
        return "coop_v1"
    if re.search(r"^Datum \d{4}-\d{2}-\d{2}", text, re.M):
        return "coop_v2"
    if "ATT BETALA" in text and re.search(r"Kvitto:\S+", text):
        return "coop_v3"
    return None


def parse_coop_v1(text: str) -> ParsedReceipt:
    """Coop 2023 - mid 2025 (TCPDF): `NAME   1STK * 18,86   18,86 SEK`."""
    lines = text.splitlines()
    store = next(l.strip() for l in lines if l.strip())
    ext_id = _search(r"Nr: (\S+)", text, "receipt number").group(1)
    m = _search(r"Datum: (\S+)\s+Tid: (\S+)", text, "date")
    when = _dt(m.group(1), m.group(2))
    total = money(_search(r"^\s+Total\s+(" + MONEY + r") SEK", text, "total", re.M).group(1))
    r = ParsedReceipt("coop_v1", "coop", store, ext_id, when, total)

    start = _index(lines, lambda l: "Datum:" in l, "date line") + 1
    end = _index(lines, lambda l: re.match(r"^\s+Total\s", l), "total line")
    body = [l for l in lines[start:end] if l.strip()]
    sek_lines = [l for l in body if l.rstrip().endswith("SEK")]
    indent = min((len(l) - len(l.lstrip()) for l in sek_lines), default=0)
    pending_qty = None
    cur: Line | None = None
    for l in body:
        ind = len(l) - len(l.lstrip())
        s = l.strip()
        m = re.match(
            r"^(.*?)\s{2,}(\d+(?:\.\d+)?)(STK|KG) \* (" + MONEY + r")\s+(" + MONEY + r") SEK$", s
        )
        if m:
            cur = Line(m.group(1).strip(), money(m.group(5)), Decimal(m.group(2)),
                       _unit(m.group(3)), money(m.group(4)))
            r.lines.append(cur)
            continue
        m = re.match(r"^(\d+(?:\.\d+)?)(STK|KG) \*$", s)
        if m:  # first line of a wrapped weighed item
            pending_qty = (Decimal(m.group(1)), _unit(m.group(2)))
            continue
        m = re.match(r"^(.*?)\s{2,}(-?\s?" + MONEY + r") SEK$", s)
        if m:
            amt = money(m.group(2))
            if amt < 0 or ind > indent:
                if cur:
                    cur.discounts.append(Discount(m.group(1).strip(), amt))
                else:
                    r.adjustments.append(Adjustment(m.group(1).strip(), amt))
                continue
            cur = Line(m.group(1).strip(), amt)
            if pending_qty:
                cur.qty, cur.unit = pending_qty
                pending_qty = None
            r.lines.append(cur)
            continue
        m = re.match(r"^(" + MONEY + r")$", s)
        if m and cur:  # trailing unit price of a wrapped weighed item
            cur.unit_price = money(m.group(1))
            continue
        r.unparsed.append(s)
    return r


def parse_coop_v2(text: str) -> ParsedReceipt:
    """Coop app, mid 2025 - early 2026: `Datum 2025-06-04 12:48`."""
    lines = text.splitlines()
    store = next(l.strip() for l in lines if l.strip())
    ext_id = _search(r"Kvitto (\S+)", text, "receipt number").group(1)
    m = _search(r"^Datum (\S+) (\S+)", text, "date", re.M)
    when = _dt(m.group(1), m.group(2))
    total = money(_search(r"^Total SEK\s+(" + MONEY + ")", text, "total", re.M).group(1))
    r = ParsedReceipt("coop_v2", "coop", store, ext_id, when, total)
    start = _index(lines, lambda l: l.startswith("Org.Nr"), "org nr line") + 1
    end = _index(lines, lambda l: l.startswith("Total SEK"), "total line")
    return _coop_modern(lines[start:end], r)


def parse_coop_v3(text: str) -> ParsedReceipt:
    """Coop, 2026 layout: dashed separators, `ATT BETALA`."""
    lines = text.splitlines()
    nonblank = [l.strip() for l in lines if l.strip()]
    store = nonblank[1] if nonblank[0] == "Coop" and len(nonblank) > 1 else nonblank[0]
    ext_id = _search(r"Kvitto:(\S+)", text, "receipt number").group(1)
    m = _search(r"^(\d{4}-\d{2}-\d{2}) (\d{2}:\d{2})", text, "date", re.M)
    when = _dt(m.group(1), m.group(2))
    total = money(_search(r"^ATT BETALA.*?(" + MONEY + r")\s*$", text, "total", re.M).group(1))
    r = ParsedReceipt("coop_v3", "coop", store, ext_id, when, total)
    seps = [i for i, l in enumerate(lines) if l.startswith("-----")]
    if len(seps) < 2:
        raise ParseError("could not find item section")
    end = _index(lines, lambda l: l.startswith("ATT BETALA"), "total line")
    body = [l for l in lines[seps[1] + 1:end] if not l.startswith("-----")]
    return _coop_modern(body, r)


def _coop_modern(body: list[str], r: ParsedReceipt) -> ParsedReceipt:
    """Coop v2/v3 items: flush-left with the price at the end, indented
    lines modify the item above. A negative flush-left line after a blank
    gap is a receipt-level adjustment."""
    cur: Line | None = None
    gap = False
    for l in body:
        if not l.strip():
            gap = True
            continue
        ind = len(l) - len(l.lstrip())
        s = l.strip()
        m = re.match(r"^(\d+(?:[.,]\d+)?) ?(STK|KG)? ?x (" + MONEY + r")$", s)
        if m and cur:
            qty = m.group(1).replace(",", ".")
            cur.qty = Decimal(qty)
            if m.group(2):
                cur.unit = _unit(m.group(2))
            else:
                cur.unit = "kg" if "." in qty else "st"
            cur.unit_price = money(m.group(3))
            continue
        m = re.match(r"^(.*?)\s{2,}(" + MONEY + r")$", s)
        if m:
            label, amt = m.group(1).strip(), money(m.group(2))
            if amt < 0 and ind == 0 and re.match(r"(?i)^pant$", label):
                # Returned bottles/cans: a refund line of its own, not a discount.
                r.lines.append(Line(label, amt))
            elif ind > 0 and cur:
                cur.discounts.append(Discount(label, amt))
            elif amt < 0 and (gap or not cur):
                r.adjustments.append(Adjustment(label, amt))
            elif amt < 0 and cur is not None:
                cur.discounts.append(Discount(label, amt))
            else:
                cur = Line(label, amt)
                r.lines.append(cur)
            gap = False
            continue
        if cur and ind == 0:  # wrapped item name
            cur.name += " " + s
            continue
        r.unparsed.append(s)
    return r


def parse_ica_kivra(text: str) -> ParsedReceipt:
    """ICA receipts downloaded from Kivra."""
    lines = text.splitlines()
    store = next(l.strip() for l in lines if l.strip() and l.strip() != "Kvitto")
    org = _search(r"Org\. nr:\s+(\S+)", text, "org nr").group(1)
    nr = _search(r"Kvittonr:\s+(\S+)", text, "receipt number").group(1)
    d = _search(r"Datum:\s+(\S+)", text, "date").group(1)
    t = _search(r"Tid:\s+(\d{2}:\d{2})", text, "time").group(1)
    ext_id = f"{org}-{d.replace('-', '')}{t.replace(':', '')}-{nr}"
    total = money(_search(r"Total:\s+(" + MONEY + ")", text, "total").group(1))
    r = ParsedReceipt("ica_kivra", "ica", store, ext_id, _dt(d, t), total)

    start = _index(lines, lambda l: l.lstrip().startswith("Beskrivning"), "item header") + 1
    end = _index(lines, lambda l: re.search(r"Total:\s+\d", l), "total line")
    cur: Line | None = None
    for l in lines[start:end]:
        s = re.sub(r"\s{2,}", "  ", l.strip())
        if not s or s.startswith("Beskrivning"):
            continue
        # name  [art.nr]  [price]  qty [unit]  sum
        m = re.match(
            r"^\*?(.*?)(?:  (\d+))?(?:  (-?\d+\.\d{2}))?  (-?\d+(?:\.\d+)?)(?: (st|kg))?  (-?\d+\.\d{2})$",
            s,
        )
        if m:
            qty, amt = Decimal(m.group(4)), Decimal(m.group(6))
            unit_price = Decimal(m.group(3)) if m.group(3) else (amt / qty if qty else amt)
            cur = Line(m.group(1).strip(), amt, qty, _unit(m.group(5)), unit_price, sku=m.group(2))
            r.lines.append(cur)
            continue
        m = re.match(r"^(.*?)  -\s?(\d+\.\d{2})$", s)
        if m:
            amt = -Decimal(m.group(2))
            if cur:
                cur.discounts.append(Discount(m.group(1).strip(), amt))
            else:
                r.adjustments.append(Adjustment(m.group(1).strip(), amt))
            continue
        r.unparsed.append(s)
    return r


def parse_ica_v2(text: str) -> ParsedReceipt:
    """ICA, late 2026 "Kvittokopia": comma decimals, `Artikelnummer`, `Betalat`."""
    lines = text.splitlines()
    store = next(l.strip() for l in lines if l.strip() and "Kvittokopia" not in l)
    org = _search(r"Org nr\s+(\S+)", text, "org nr").group(1)
    nr = _search(r"Kvitto nr\s+(\S+)", text, "receipt number").group(1)
    d = _search(r"Datum\s+(\d{4}-\d{2}-\d{2})", text, "date").group(1)
    t = _search(r"Tid\s+(\d{2}:\d{2})", text, "time").group(1)
    ext_id = f"{org}-{d.replace('-', '')}{t.replace(':', '')}-{nr}"
    total = money(_search(r"^\s*Betalat\s+(" + MONEY + r")\s*$", text, "total", re.M).group(1))
    r = ParsedReceipt("ica_v2", "ica", store, ext_id, _dt(d, t), total)

    start = _index(lines, lambda l: l.lstrip().startswith("Beskrivning"), "item header") + 1
    end = _index(lines, lambda l: re.match(r"^\s*Betalat\s", l), "total line")
    num = r"-?\d+,\d{2}"
    cur: Line | None = None
    for l in lines[start:end]:
        s = re.sub(r"\s{2,}", "  ", l.strip())
        if not s:
            continue
        # name  [art.nr]  [price]  qty [unit]  sum
        m = re.match(
            r"^\*?(.*?)(?:  (\d+))?(?:  (" + num + r"))?  (-?\d+,\d+)(?: (st|kg))?  (" + num + r")$", s
        )
        if m:
            qty, amt = money(m.group(4)), money(m.group(6))
            unit_price = money(m.group(3)) if m.group(3) else (amt / qty if qty else amt)
            cur = Line(m.group(1).strip(), amt, qty, _unit(m.group(5)), unit_price, sku=m.group(2))
            r.lines.append(cur)
            continue
        m = re.match(r"^(.*?)  (-\s?\d+,\d{2})$", s)
        if m:
            amt = money(m.group(2))
            if cur:
                cur.discounts.append(Discount(m.group(1).strip(), amt))
            else:
                r.adjustments.append(Adjustment(m.group(1).strip(), amt))
            continue
        r.unparsed.append(s)
    return r


PARSERS = {
    "coop_v1": parse_coop_v1,
    "coop_v2": parse_coop_v2,
    "coop_v3": parse_coop_v3,
    "ica_kivra": parse_ica_kivra,
    "ica_v2": parse_ica_v2,
}

FORMAT_LABELS = {
    "coop_v1": "Coop (2023–2025)",
    "coop_v2": "Coop-appen (2025–2026)",
    "coop_v3": "Coop (2026)",
    "ica_kivra": "ICA via Kivra",
    "ica_v2": "ICA (2026)",
    "manual": "Manuellt",
}


def parse_rules(text: str) -> ParsedReceipt:
    fmt = detect(text)
    if fmt is None:
        raise ParseError("unknown format")
    r = PARSERS[fmt](text)
    r.reconcile()
    return r
