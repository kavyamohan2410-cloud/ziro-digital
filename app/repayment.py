"""Turns a vendor's list of past invoices into simple counts."""
import json
from datetime import date
from typing import Optional

from .config import DATA_DIR
from .models import RepaymentSummary


def load_history_db() -> dict:
    with open(DATA_DIR / "repayment_history.json", encoding="utf-8") as f:
        return json.load(f)["vendors"]


def summarise(records: Optional[list], source: str) -> RepaymentSummary:
    if not records:
        return RepaymentSummary(False, source=source)
    on_time = late = defaults = 0
    days_late = []
    for r in records:
        if r["status"] == "DEFAULTED":
            defaults += 1
        elif r["status"] == "PAID":
            d = (date.fromisoformat(r["paid_date"]) - date.fromisoformat(r["due_date"])).days
            if d > 0:
                late += 1
                days_late.append(d)
            else:
                on_time += 1
    avg_late = sum(days_late) / len(days_late) if days_late else 0.0
    avg_amt = sum(r["amount"] for r in records) / len(records)
    return RepaymentSummary(True, len(records), on_time, late, defaults,
                            round(avg_late, 1), round(avg_amt, 2), source)


def lookup(seller_gstin: str, override: Optional[dict] = None) -> RepaymentSummary:
    """override = uploaded JSON {"history": [...]} ; otherwise use the mock database."""
    if override is not None:
        return summarise(override.get("history"), "uploaded file")
    vendor = load_history_db().get(seller_gstin)
    return summarise(vendor["history"] if vendor else None, "mock database")
