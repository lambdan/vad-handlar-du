"""Parsed receipt structure shared by all parsers (rule-based and LLM)."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal

TOLERANCE = Decimal("0.02")


@dataclass
class Discount:
    label: str
    amount: Decimal  # negative
    informational: bool = False  # already included in the line amount


@dataclass
class Line:
    name: str
    amount: Decimal  # gross line amount as printed
    qty: Decimal = Decimal(1)
    unit: str = "st"  # "st" | "kg"
    unit_price: Decimal | None = None
    sku: str | None = None
    discounts: list[Discount] = field(default_factory=list)

    @property
    def net(self) -> Decimal:
        return self.amount + sum(
            (d.amount for d in self.discounts if not d.informational), Decimal(0)
        )

    @property
    def effective_unit_price(self) -> Decimal:
        if self.unit_price is not None:
            return self.unit_price
        return self.amount / self.qty if self.qty else self.amount


@dataclass
class Adjustment:
    """Receipt-level discount, e.g. "MÅNADSBONUS 40 KR"."""

    label: str
    amount: Decimal


@dataclass
class ParsedReceipt:
    format: str
    chain: str  # "coop" | "ica" | "other"
    store: str
    external_id: str
    purchased_at: datetime  # timezone-aware
    total: Decimal
    lines: list[Line] = field(default_factory=list)
    adjustments: list[Adjustment] = field(default_factory=list)
    unparsed: list[str] = field(default_factory=list)

    @property
    def computed_total(self) -> Decimal:
        return sum((l.net for l in self.lines), Decimal(0)) + sum(
            (a.amount for a in self.adjustments), Decimal(0)
        )

    @property
    def reconciles(self) -> bool:
        return abs(self.computed_total - self.total) < TOLERANCE

    def reconcile(self) -> bool:
        """Check the lines against the printed total.

        Some receipts print discounts that are already included in the line
        price ("you saved"). If the sum only matches with the discounts treated
        as informational, mark them so.
        """
        if self.reconciles:
            return True
        gross = sum((l.amount for l in self.lines), Decimal(0)) + sum(
            (a.amount for a in self.adjustments), Decimal(0)
        )
        if any(l.discounts for l in self.lines) and abs(gross - self.total) < TOLERANCE:
            for l in self.lines:
                for d in l.discounts:
                    d.informational = True
            return True
        return False
