"""Receipt parsing with a local LLM through Ollama's structured output.

The model only transcribes what is printed (names, amounts, quantities,
discounts, total). All arithmetic, and the check against the printed total,
happens in Python.
"""
from __future__ import annotations

import json
from datetime import datetime
from decimal import Decimal, InvalidOperation
from zoneinfo import ZoneInfo

import httpx

from .model import Adjustment, Discount, Line, ParsedReceipt
from .rules import ParseError

TZ = ZoneInfo("Europe/Stockholm")

SCHEMA = {
    "type": "object",
    "properties": {
        "store": {"type": "string"},
        "chain": {"type": "string", "enum": ["coop", "ica", "other"]},
        "receipt_number": {"type": "string"},
        "date": {"type": "string", "description": "YYYY-MM-DD"},
        "time": {"type": "string", "description": "HH:MM"},
        "total": {"type": "number"},
        "items": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "name": {"type": "string"},
                    "amount": {"type": "number"},
                    "quantity": {"type": "number"},
                    "unit": {"type": "string", "enum": ["st", "kg"]},
                    "unit_price": {"type": ["number", "null"]},
                    "discounts": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "label": {"type": "string"},
                                "amount": {"type": "number"},
                            },
                            "required": ["label", "amount"],
                        },
                    },
                },
                "required": ["name", "amount", "quantity", "unit", "discounts"],
            },
        },
        "receipt_discounts": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"label": {"type": "string"}, "amount": {"type": "number"}},
                "required": ["label", "amount"],
            },
        },
    },
    "required": ["store", "chain", "receipt_number", "date", "time", "total", "items",
                 "receipt_discounts"],
}

PROMPT = """You transcribe Swedish grocery receipts into JSON. Copy values exactly as printed.

Rules:
- items: every purchased product line, in order. "amount" is the line amount printed for
  that product before discounts. Deposit lines (Pant) are items too.
- quantity/unit: from lines like "2 STK x 16,99", "1.008 x 19.95" (kg), "0.682KG *".
  Default quantity 1, unit "st".
- discounts on an item: negative amounts printed under that item (offers like
  "2 för 25", "MÅNADSBONUS", "rabatt"). Always negative numbers.
- receipt_discounts: negative amounts that apply to the whole receipt, not a product.
- total: the amount to pay (Total / ATT BETALA / Total SEK).
- Swedish decimal commas become dots. Do not compute anything; do not invent lines.

Receipt text:
"""


def _dec(v) -> Decimal:
    try:
        return Decimal(str(v)).quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError) as e:
        raise ParseError(f"bad number from model: {v!r}") from e


def from_json(data: dict) -> ParsedReceipt:
    try:
        when = datetime.strptime(f"{data['date']} {data['time'][:5]}", "%Y-%m-%d %H:%M")
    except (KeyError, ValueError) as e:
        raise ParseError(f"bad date from model: {e}") from e
    r = ParsedReceipt(
        format="llm",
        chain=str(data.get("chain")) if data.get("chain") in ("coop", "ica") else "other",
        store=(data.get("store") or "Okänd butik").strip(),
        external_id=(data.get("receipt_number") or "").strip(),
        purchased_at=when.replace(tzinfo=TZ),
        total=_dec(data.get("total", 0)),
    )
    if not r.external_id:
        r.external_id = f"llm-{when:%Y%m%d%H%M}-{r.total}"
    for it in data.get("items", []):
        qty = _dec(it.get("quantity") or 1)
        line = Line(
            name=str(it.get("name", "")).strip() or "?",
            amount=_dec(it.get("amount", 0)),
            qty=qty if qty > 0 else Decimal(1),
            unit="kg" if it.get("unit") == "kg" else "st",
            unit_price=_dec(it["unit_price"]) if it.get("unit_price") not in (None, 0) else None,
        )
        for d in it.get("discounts", []) or []:
            amt = _dec(d.get("amount", 0))
            line.discounts.append(Discount(str(d.get("label", "")).strip(), -abs(amt)))
        r.lines.append(line)
    for d in data.get("receipt_discounts", []) or []:
        amt = _dec(d.get("amount", 0))
        r.adjustments.append(Adjustment(str(d.get("label", "")).strip(), -abs(amt)))
    r.reconcile()
    return r


def parse_llm(text: str, base_url: str, model: str, timeout: float = 600) -> ParsedReceipt:
    try:
        resp = httpx.post(
            f"{base_url.rstrip('/')}/api/chat",
            json={
                "model": model,
                "messages": [{"role": "user", "content": PROMPT + text}],
                "format": SCHEMA,
                "stream": False,
                "options": {"temperature": 0},
            },
            timeout=timeout,
        )
        resp.raise_for_status()
        content = resp.json()["message"]["content"]
        data = json.loads(content)
    except (httpx.HTTPError, KeyError, json.JSONDecodeError) as e:
        raise ParseError(f"AI parsing failed: {e}") from e
    return from_json(data)
