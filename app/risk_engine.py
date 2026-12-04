"""Transparent weighted risk model. NO black box, NO LLM.

  Score = GST (max 30) + Duplicate (max 25) + Repayment (max 25)
        + Invoice anomaly (max 10) + Info mismatch (max 10)        = 0..100

Every point added is recorded as a RiskItem with a plain-English reason, and
every worrying fact becomes a Flag. Some flags FORCE a minimum decision
(REVIEW or REJECT) no matter how low the number is - see decision_engine.py.
"""
from datetime import date
from difflib import SequenceMatcher

from . import config as C
from .models import Flag, Invoice, RiskItem, RiskResult


def _name_norm(n: str) -> str:
    n = (n or "").lower()
    for w in ["private limited", "pvt ltd", "pvt. ltd.", "limited", "ltd", "llp", "&", ".", ","]:
        n = n.replace(w, " ")
    return " ".join(n.split())


def _names_match(a, b) -> bool:
    return SequenceMatcher(None, _name_norm(a), _name_norm(b)).ratio() >= C.NAME_SIMILARITY_MIN


def _gst_party(label, chk, items, flags):
    pts = C.GST_PARTY_POINTS.get(chk.status, 0)
    reason = {
        "INVALID_FORMAT": f"{label} GSTIN is structurally INVALID: {chk.format_reason}",
        "NOT_FOUND": f"{label} GSTIN format is valid but no mock compliance record exists",
        "ACTIVE": f"{label} GSTIN is ACTIVE in mock records",
        "HIGH_RISK": f"{label} GSTIN is marked HIGH_RISK in mock records",
        "SUSPENDED": f"{label} GSTIN is SUSPENDED in mock records",
        "CANCELLED": f"{label} GSTIN is CANCELLED in mock records",
    }[chk.status]
    if chk.status == "ACTIVE" and chk.filings_on_time_last_6 is not None \
            and chk.filings_on_time_last_6 <= C.GST_POOR_FILING_THRESHOLD:
        pts += C.GST_POOR_FILING_POINTS
        reason += f" but only {chk.filings_on_time_last_6}/6 recent returns were filed on time"
        flags.append(Flag(f"{label.upper()}_POOR_FILING", "WARNING",
                          f"{label} filed only {chk.filings_on_time_last_6}/6 recent GST returns on time (mock data)"))
    items.append(RiskItem("GST", f"{label} GST status", pts, 15, reason))
    if chk.status == "INVALID_FORMAT":
        flags.append(Flag(f"{label.upper()}_GSTIN_INVALID", "CRITICAL", reason, "REVIEW"))
    elif chk.status == "NOT_FOUND":
        flags.append(Flag(f"{label.upper()}_GSTIN_NOT_FOUND", "WARNING", reason, "REVIEW"))
    elif chk.status == "CANCELLED":
        flags.append(Flag(f"{label.upper()}_GSTIN_CANCELLED", "CRITICAL", reason, "REJECT"))
    elif chk.status in ("SUSPENDED", "HIGH_RISK"):
        flags.append(Flag(f"{label.upper()}_GSTIN_{chk.status}", "CRITICAL", reason, "REVIEW"))


def compute_risk(inv: Invoice, seller, buyer, entered_buyer, dup, rep) -> RiskResult:
    items, flags = [], []

    # ---- 1. GST ----------------------------------------------------------
    _gst_party("Seller", seller, items, flags)
    _gst_party("Buyer", buyer, items, flags)

    # ---- 2. Duplicate ------------------------------------------------------
    dpts = C.DUPLICATE_POINTS[dup.status]
    items.append(RiskItem("DUPLICATE", "Duplicate check", dpts, 25, dup.explanation))
    if dup.status == "CONFIRMED DUPLICATE":
        flags.append(Flag("DUPLICATE_CONFIRMED", "CRITICAL", dup.explanation, "REJECT"))
    elif dup.status == "POSSIBLE DUPLICATE":
        flags.append(Flag("DUPLICATE_POSSIBLE", "CRITICAL", dup.explanation, "REVIEW"))

    # ---- 3. Repayment --------------------------------------------------------
    if not rep.history_found or rep.total_invoices < C.MIN_HISTORY_RECORDS:
        items.append(RiskItem("REPAYMENT", "Repayment history", C.NO_HISTORY_POINTS, 25,
                              f"Missing or too thin ({rep.total_invoices} records, need {C.MIN_HISTORY_RECORDS}+) - treated as unknown risk"))
        flags.append(Flag("NO_REPAYMENT_HISTORY", "WARNING",
                          "No / insufficient repayment history for this vendor", "REVIEW"))
    else:
        late_rate = rep.late / rep.total_invoices
        p_late = min(C.LATE_FREQUENCY_MAX, round(late_rate * 16, 1))
        p_days = min(C.DAYS_LATE_MAX, round(rep.avg_days_late / 7.5, 1))
        p_def = min(C.DEFAULT_MAX, rep.defaults * C.DEFAULT_POINTS_EACH)
        items.append(RiskItem("REPAYMENT", "Late-payment frequency", p_late, 8,
                              f"{rep.late}/{rep.total_invoices} invoices paid late ({late_rate:.0%})"))
        items.append(RiskItem("REPAYMENT", "Delay severity", p_days, 4,
                              f"Average delay on late invoices = {rep.avg_days_late} days"))
        items.append(RiskItem("REPAYMENT", "Defaults", p_def, 13,
                              f"{rep.defaults} defaulted invoice(s), {C.DEFAULT_POINTS_EACH} points each"))
        if rep.defaults >= C.REJECT_DEFAULT_COUNT:
            flags.append(Flag("REPEATED_DEFAULTS", "CRITICAL",
                              f"Vendor has {rep.defaults} past defaults", "REJECT"))
        elif rep.defaults == 1:
            flags.append(Flag("PAST_DEFAULT", "CRITICAL", "Vendor has 1 past default", "REVIEW"))
        if late_rate > 0.25:
            flags.append(Flag("FREQUENT_LATE_PAYMENTS", "WARNING",
                              f"Late on {late_rate:.0%} of past invoices", "REVIEW"))
        elif rep.late > 0:
            flags.append(Flag("SOME_LATE_PAYMENTS", "INFO", f"{rep.late} late payment(s) in history"))

    # ---- 4. Invoice anomaly ----------------------------------------------------
    a_pts, a_notes = 0, []
    if rep.history_found and rep.avg_invoice_amount > 0:
        ratio = inv.total_amount / rep.avg_invoice_amount
        if ratio > 5:
            a_pts += C.AMOUNT_5X_POINTS
            a_notes.append(f"amount is {ratio:.1f}x the vendor's usual invoice")
        elif ratio > 3:
            a_pts += C.AMOUNT_3X_POINTS
            a_notes.append(f"amount is {ratio:.1f}x the vendor's usual invoice")
        if ratio > 3:
            flags.append(Flag("AMOUNT_ANOMALY", "WARNING", f"Invoice is {ratio:.1f}x vendor average", "REVIEW"))
    if inv.total_amount > C.AUTO_APPROVE_LIMIT_INR:
        flags.append(Flag("HIGH_INVOICE_AMOUNT", "WARNING",
                          f"Amount above demo auto-approval limit of INR {C.AUTO_APPROVE_LIMIT_INR:,.0f}", "REVIEW"))
        a_notes.append("above auto-approval limit")
    if inv.subtotal is not None and inv.tax_amount is not None \
            and abs(inv.subtotal + inv.tax_amount - inv.total_amount) > 1.0:
        a_pts += C.TOTALS_MISMATCH_POINTS
        a_notes.append("subtotal + GST does not equal total")
        flags.append(Flag("TOTAL_MISMATCH", "CRITICAL",
                          f"Subtotal {inv.subtotal:,.2f} + GST {inv.tax_amount:,.2f} != total {inv.total_amount:,.2f}", "REVIEW"))
    if inv.line_items:
        li_sum = sum(li.amount for li in inv.line_items)
        if inv.subtotal is not None and abs(li_sum - inv.subtotal) > 1.0:
            a_pts += C.TOTALS_MISMATCH_POINTS
            a_notes.append("line items do not add up to subtotal")
            flags.append(Flag("LINE_ITEM_MISMATCH", "CRITICAL",
                              f"Line items sum {li_sum:,.2f} != subtotal {inv.subtotal:,.2f}", "REVIEW"))
    tenor = (date.fromisoformat(inv.due_date) - date.fromisoformat(inv.invoice_date)).days
    if tenor < 0:
        a_pts += C.DUE_BEFORE_INVOICE_POINTS
        a_notes.append("due date is before invoice date")
        flags.append(Flag("DUE_DATE_INVALID", "CRITICAL", "Due date is before invoice date", "REVIEW"))
    elif tenor > C.LONG_TENOR_DAYS:
        a_pts += C.LONG_TENOR_POINTS
        a_notes.append(f"long payment term ({tenor} days)")
        flags.append(Flag("LONG_TENOR", "WARNING", f"Payment term of {tenor} days exceeds {C.LONG_TENOR_DAYS}"))
    a_pts = min(a_pts, C.MAX_POINTS["ANOMALY"])
    items.append(RiskItem("ANOMALY", "Invoice anomalies", a_pts, 10,
                          "; ".join(a_notes) if a_notes else "No amount / arithmetic / date anomalies"))

    # ---- 5. Information mismatch -------------------------------------------
    m_pts, m_notes = 0, []
    if entered_buyer is not None and entered_buyer.gstin != inv.buyer_gstin:
        m_pts += C.BUYER_GSTIN_MISMATCH_POINTS
        m_notes.append(f"buyer GSTIN on invoice ({inv.buyer_gstin}) differs from the one entered by underwriter ({entered_buyer.gstin})")
        flags.append(Flag("BUYER_GSTIN_MISMATCH", "CRITICAL", m_notes[-1], "REVIEW"))
    elif entered_buyer is None:
        flags.append(Flag("BUYER_GSTIN_NOT_PROVIDED", "INFO", "Underwriter did not enter a buyer GSTIN to cross-check"))
    for label, chk, name in [("Seller", seller, inv.seller_name), ("Buyer", buyer, inv.buyer_name)]:
        if chk.registered_name and not _names_match(name, chk.registered_name):
            m_pts += C.NAME_MISMATCH_POINTS
            m_notes.append(f"{label} name '{name}' differs from mock registered name '{chk.registered_name}'")
            flags.append(Flag(f"{label.upper()}_NAME_MISMATCH", "CRITICAL", m_notes[-1], "REVIEW"))
    if inv.seller_gstin == inv.buyer_gstin or _name_norm(inv.seller_name) == _name_norm(inv.buyer_name):
        m_pts += C.SELF_BILLING_POINTS
        m_notes.append("seller and buyer look identical (self-billing)")
        flags.append(Flag("SELF_BILLING", "CRITICAL", m_notes[-1], "REJECT"))
    m_pts = min(m_pts, C.MAX_POINTS["MISMATCH"])
    items.append(RiskItem("MISMATCH", "Seller/buyer information", m_pts, 10,
                          "; ".join(m_notes) if m_notes else "Names and GSTINs are consistent"))

    totals = {}
    for it in items:
        totals[it.category] = totals.get(it.category, 0) + it.points
    for k, cap in C.MAX_POINTS.items():
        totals[k] = min(totals.get(k, 0), cap)
    score = int(round(min(100, sum(totals.values()))))
    return RiskResult(items, totals, score, flags)
