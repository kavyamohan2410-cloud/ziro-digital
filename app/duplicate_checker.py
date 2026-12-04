"""Duplicate invoice detection using a local SQLite database.

The 'previously funded invoices' table is loaded from data/funded_invoices.json
into an in-memory SQLite DB every run (mock data, fully reproducible).
"""
import json
import sqlite3
from datetime import date
from difflib import SequenceMatcher

from .config import (AMOUNT_TOLERANCE_PCT, DATA_DIR, SIMILARITY_THRESHOLD, SIM_WEIGHTS)
from .models import DuplicateCheckLine, DuplicateReport, Invoice


def load_db() -> sqlite3.Connection:
    con = sqlite3.connect(":memory:")
    con.row_factory = sqlite3.Row
    con.execute("""CREATE TABLE funded_invoices (
        invoice_number TEXT, seller_gstin TEXT, seller_name TEXT, buyer_gstin TEXT,
        amount REAL, invoice_date TEXT, funded_on TEXT, status TEXT)""")
    with open(DATA_DIR / "funded_invoices.json", encoding="utf-8") as f:
        rows = json.load(f)["invoices"]
    con.executemany(
        "INSERT INTO funded_invoices VALUES (:invoice_number,:seller_gstin,:seller_name,"
        ":buyer_gstin,:amount,:invoice_date,:funded_on,:status)", rows)
    return con


def _norm(n: str) -> str:
    return "".join(ch for ch in (n or "").upper() if ch.isalnum())


def _amount_close(a: float, b: float) -> bool:
    return abs(a - b) <= max(a, b) * AMOUNT_TOLERANCE_PCT / 100


def similarity(inv: Invoice, rec: dict) -> float:
    """0..1 score: how alike is this funded record to the new invoice?"""
    w = SIM_WEIGHTS
    s = 0.0
    s += w["seller"] * (inv.seller_gstin == rec["seller_gstin"])
    s += w["buyer"] * (inv.buyer_gstin == rec["buyer_gstin"])
    rel = abs(inv.total_amount - rec["amount"]) / max(inv.total_amount, rec["amount"])
    s += w["amount"] * (1 - rel / 0.10 if rel < 0.10 else 0)       # 0 once >10% apart
    try:
        days = abs((date.fromisoformat(inv.invoice_date) - date.fromisoformat(rec["invoice_date"])).days)
        s += w["date"] * (max(0, 1 - days / 15))                   # 0 once >15 days apart
    except (ValueError, TypeError):
        pass
    s += w["number"] * SequenceMatcher(None, _norm(inv.invoice_number), _norm(rec["invoice_number"])).ratio()
    return round(s, 3)


def check_duplicates(inv: Invoice, con: sqlite3.Connection = None) -> DuplicateReport:
    con = con or load_db()
    recs = [dict(r) for r in con.execute("SELECT * FROM funded_invoices")]
    num = _norm(inv.invoice_number)

    same_num = [r for r in recs if _norm(r["invoice_number"]) == num]
    same_num_same_seller = [r for r in same_num if r["seller_gstin"] == inv.seller_gstin]
    same_num_diff_seller = [r for r in same_num if r["seller_gstin"] != inv.seller_gstin]
    same_amount = [r for r in recs if _amount_close(r["amount"], inv.total_amount)]
    same_buyer_amount = [r for r in same_amount if r["buyer_gstin"] == inv.buyer_gstin]
    same_seller_buyer_amount = [r for r in same_buyer_amount if r["seller_gstin"] == inv.seller_gstin]
    sims = sorted(((similarity(inv, r), r) for r in recs), key=lambda x: -x[0])
    best_sim, best_rec = sims[0] if sims else (0.0, None)

    def ids(rs): return ", ".join(r["invoice_number"] for r in rs) or "-"
    checks = [
        DuplicateCheckLine("Invoice number already funded (any seller)", bool(same_num), ids(same_num)),
        DuplicateCheckLine("Same invoice number + SAME seller", bool(same_num_same_seller), ids(same_num_same_seller)),
        DuplicateCheckLine("Same invoice number + DIFFERENT seller", bool(same_num_diff_seller), ids(same_num_diff_seller)),
        DuplicateCheckLine("Identical billing amount (+/-0.5%)", bool(same_amount), ids(same_amount)),
        DuplicateCheckLine("Same buyer + same amount", bool(same_buyer_amount), ids(same_buyer_amount)),
        DuplicateCheckLine("Same seller + same buyer + same amount", bool(same_seller_buyer_amount), ids(same_seller_buyer_amount)),
        DuplicateCheckLine(f"Highly similar record (score >= {SIMILARITY_THRESHOLD})",
                           best_sim >= SIMILARITY_THRESHOLD,
                           f"best similarity {best_sim} vs {best_rec['invoice_number'] if best_rec else '-'}"),
    ]

    status, why, matched = "NO DUPLICATE", "No funded invoice matches this one.", []
    confirmed = [r for r in same_num_same_seller if _amount_close(r["amount"], inv.total_amount)]
    if confirmed:
        status, matched = "CONFIRMED DUPLICATE", confirmed
        why = (f"Invoice {inv.invoice_number} from the same seller with the same amount was already funded "
               f"on {confirmed[0]['funded_on']}. This is a double-financing attempt.")
    elif same_num_same_seller:
        status, matched = "POSSIBLE DUPLICATE", same_num_same_seller
        why = "Same seller re-used an already-funded invoice number with a DIFFERENT amount (possible altered resubmission)."
    elif same_num_diff_seller:
        status, matched = "POSSIBLE DUPLICATE", same_num_diff_seller
        why = "The same invoice number was funded for a DIFFERENT seller. Could be coincidence or forgery; needs human check."
    elif same_seller_buyer_amount:
        status, matched = "POSSIBLE DUPLICATE", same_seller_buyer_amount
        why = "Same seller, same buyer and same amount as a funded invoice under a different number (possible re-billing)."
    elif same_buyer_amount:
        status, matched = "POSSIBLE DUPLICATE", same_buyer_amount
        why = "Same buyer and same amount as a funded invoice from another seller."
    elif best_sim >= SIMILARITY_THRESHOLD:
        status, matched = "POSSIBLE DUPLICATE", [best_rec]
        why = f"Record is highly similar (score {best_sim}) to an already funded invoice."
    elif same_amount:
        why = ("No duplicate. Note: an identical amount exists on an unrelated funded invoice "
               "(different seller and buyer) - recorded for information only.")
    return DuplicateReport(status, checks, matched, best_sim, why)
