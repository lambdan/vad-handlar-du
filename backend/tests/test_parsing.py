from __future__ import annotations

import os
from decimal import Decimal
from pathlib import Path

import pytest

from vhd.parsing import detect, parse_rules
from vhd.parsing.llm import from_json

from .conftest import fixture_text


@pytest.mark.parametrize("name", ["coop_v1", "coop_v2", "coop_v3", "ica_kivra"])
def test_detect_and_reconcile(name):
    text = fixture_text(f"{name}.txt")
    assert detect(text) == name
    r = parse_rules(text)
    assert r.format == name
    assert r.reconciles, (r.total, r.computed_total)
    assert not r.unparsed


def test_coop_v1_details():
    r = parse_rules(fixture_text("coop_v1.txt"))
    assert r.chain == "coop" and r.store == "Coop Testköping"
    assert r.external_id == "24240000-005-11111"
    assert r.purchased_at.isoformat() == "2024-03-02T13:48:31+01:00"
    salad = r.lines[0]
    assert (salad.name, salad.qty, salad.unit, salad.unit_price) == (
        "SALLADSBUFFE FÄRSK", Decimal("0.500"), "kg", Decimal("139.00"))
    energy = r.lines[4]
    assert energy.qty == 2 and energy.net == Decimal("25.00")
    assert r.lines[5].name == "Pant" and r.lines[5].amount == Decimal("-10.00")


def test_coop_v2_details():
    r = parse_rules(fixture_text("coop_v2.txt"))
    milk, candy, pasta, deposit, pant = r.lines
    assert milk.qty == 2 and milk.unit_price == Decimal("23.95") and milk.net == Decimal("40.00")
    assert candy.unit == "kg" and candy.qty == Decimal("0.328")
    assert candy.discounts[0].label == "MÅNADSBONUS 20KR"
    assert deposit.name == "Deposit"
    assert pant.name == "Pant" and pant.amount == Decimal("-12.00"), "pant return is its own line"
    assert [a.label for a in r.adjustments] == ["MÅNADSBONUS 40 KR"]


def test_coop_v3_receipt_level_discount():
    r = parse_rules(fixture_text("coop_v3.txt"))
    assert r.store == "Coop Testköping"
    assert r.lines[0].unit == "kg" and r.lines[2].qty == 2
    assert r.adjustments[0].amount == Decimal("-14.90")


def test_ica_details():
    r = parse_rules(fixture_text("ica_kivra.txt"))
    assert r.chain == "ica"
    names = [l.name for l in r.lines]
    assert names == ["LÄSK BURK", "Pant", "Vetefralla", "Presentkort", "Lösvikt Nötter"]
    assert r.lines[2].discounts[0].amount == Decimal("-14.00")
    assert r.lines[3].unit_price == Decimal("50.00")
    assert r.lines[4].unit == "kg"


def test_informational_discounts():
    """Discount lines already included in the item price are detected by the total."""
    text = fixture_text("coop_v1.txt").replace("130,40 SEK", "135,40 SEK")
    r = parse_rules(text)
    assert r.reconciles
    assert r.lines[4].discounts[0].informational


def test_mismatch_is_flagged():
    text = fixture_text("coop_v3.txt").replace("118.06", "200.00")
    assert not parse_rules(text).reconciles


def test_llm_json_is_checked_in_python():
    data = {
        "store": "Testbutik", "chain": "other", "receipt_number": "A1", "date": "2026-01-02",
        "time": "10:00", "total": 30.5,
        "items": [
            {"name": "Mjölk", "amount": 20, "quantity": 1, "unit": "st", "discounts": []},
            {"name": "Bröd", "amount": 15.5, "quantity": 1, "unit": "st",
             "discounts": [{"label": "Rabatt", "amount": 5}]},  # sign fixed to negative
        ],
        "receipt_discounts": [],
    }
    r = from_json(data)
    assert r.reconciles and r.lines[1].discounts[0].amount == Decimal("-5")
    data["total"] = 99
    assert not from_json(data).reconciles


@pytest.mark.skipif(not os.environ.get("RECEIPTS_DIR"), reason="set RECEIPTS_DIR to run on real receipts")
def test_real_receipts():
    from vhd.parsing import pdf_to_text

    failures = []
    for p in sorted(Path(os.environ["RECEIPTS_DIR"]).rglob("*.pdf")):
        r = parse_rules(pdf_to_text(p.read_bytes()))
        if not r.reconciles or r.unparsed:
            failures.append(p.name)
    assert not failures
