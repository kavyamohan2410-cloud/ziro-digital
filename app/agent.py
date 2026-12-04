"""The agent: runs every step in a fixed, auditable order.

upload -> extract -> validate GSTINs -> mock GST lookup -> duplicate check
       -> repayment history -> risk score -> decision + rate -> (cash-flow, term sheet)
       -> report (+ optional LLM summary)

Each step appends a line to the audit trail. If extraction is incomplete we STOP and
return REVIEW (fail safe) instead of guessing.
"""
from datetime import date, datetime
from typing import Optional

from .cashflow import estimate_default_probability
from .decision_engine import decide, recommend_rate
from .duplicate_checker import check_duplicates, load_db
from .gst_validator import check_gstin
from .invoice_parser import parse_invoice
from .llm_explainer import explain
from .models import Decision, RateRecommendation, UnderwritingResult
from .repayment import lookup
from .report_generator import SAFE_FAIL_MSG, build_report
from .risk_engine import compute_risk
from .term_sheet import generate_term_sheet


def run_underwriting(file_bytes: bytes, filename: str, entered_buyer_gstin: Optional[str] = None,
                     history_override: Optional[dict] = None, as_of: Optional[date] = None,
                     use_llm: bool = False) -> UnderwritingResult:
    as_of = as_of or date.today()
    trail = []
    def log(msg): trail.append(f"[{datetime.now().strftime('%H:%M:%S')}] {msg}")

    log(f"Received '{filename}' ({len(file_bytes)} bytes). Buyer GSTIN entered by user: {entered_buyer_gstin or 'none'}")
    ex = parse_invoice(file_bytes, filename)
    log(f"Extraction method={ex.method}, confidence={ex.confidence}, missing={ex.missing_fields or 'none'}")
    res = UnderwritingResult(extraction=ex, audit_trail=trail)

    if not ex.complete:
        log("SAFE FAILURE: required fields missing - no guessing. Decision = REVIEW.")
        res.decision = Decision("REVIEW", "REVIEW", ["Required invoice fields missing"], SAFE_FAIL_MSG)
        res.rate = RateRecommendation(False, None, None, "No rate: invoice could not be verified.")
        res.report_markdown = build_report(res)
        return res

    inv = ex.invoice
    res.seller_gst = check_gstin(inv.seller_gstin)
    res.buyer_gst = check_gstin(inv.buyer_gstin)
    entered = (entered_buyer_gstin or "").strip().upper()
    res.entered_buyer_gst = check_gstin(entered) if entered else None
    log(f"Seller GSTIN format valid={res.seller_gst.format_valid}, mock status={res.seller_gst.status}")
    log(f"Buyer GSTIN (invoice) format valid={res.buyer_gst.format_valid}, mock status={res.buyer_gst.status}")
    if res.entered_buyer_gst:
        log(f"Buyer GSTIN (entered) format valid={res.entered_buyer_gst.format_valid}, mock status={res.entered_buyer_gst.status}")

    res.duplicate = check_duplicates(inv, load_db())
    log(f"Duplicate check -> {res.duplicate.status} (best similarity {res.duplicate.best_similarity})")

    res.repayment = lookup(inv.seller_gstin, history_override)
    log(f"Repayment history ({res.repayment.source}): records={res.repayment.total_invoices}, "
        f"late={res.repayment.late}, defaults={res.repayment.defaults}")

    res.risk = compute_risk(inv, res.seller_gst, res.buyer_gst, res.entered_buyer_gst, res.duplicate, res.repayment)
    log(f"Risk score = {res.risk.score}/100; category totals {res.risk.category_totals}; "
        f"flags: {[f.code for f in res.risk.flags if f.severity != 'INFO'] or 'none'}")

    res.decision = decide(res.risk, ex)
    log(f"Decision = {res.decision.decision} (score band said {res.decision.score_based})")

    rep = res.repayment
    late_rate = rep.late / rep.total_invoices if rep.total_invoices else 0.0
    res.cashflow = estimate_default_probability(inv.seller_gstin, late_rate, rep.defaults)
    pd_pct = res.cashflow["probability_of_default_pct"] if res.cashflow else None
    if res.cashflow:
        log(f"Simulated cash-flow PD = {pd_pct}% (feeds the rate premium only; does not change score or decision)")
    else:
        log("No simulated bank ledger for this vendor - no cash-flow premium applied")

    res.rate = recommend_rate(res.risk.score, res.decision.decision, pd_pct)
    log(f"Dynamic rate: {res.rate.rate_pct if res.rate.applicable else 'not offered'} "
        f"(indicative {res.rate.indicative_rate_pct}%)")

    if res.decision.decision == "APPROVE":
        res.term_sheet, res.term_sheet_pdf = generate_term_sheet(
            inv, res.rate.rate_pct, as_of, res.rate.components, res.risk.score, pd_pct)
        log("Term sheet letter generated (APPROVE only; markdown + PDF)")

    if use_llm:
        res.llm_summary = explain(res)
        log("LLM summary " + ("added" if res.llm_summary else "skipped (no API key)"))
    res.report_markdown = build_report(res)
    return res
