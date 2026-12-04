import json
from datetime import date
from pathlib import Path

import pytest

from app.agent import run_underwriting
from app.duplicate_checker import check_duplicates
from app.gst_validator import compute_checksum_char, validate_gstin_format
from app.invoice_parser import parse_invoice
from app.models import Invoice

ROOT = Path(__file__).resolve().parent.parent
CASES = json.loads((ROOT / "data/test_cases.json").read_text())
AS_OF = date(2026, 12, 3)


def run(case):
    p = ROOT / "sample_invoices" / case["file"]
    return run_underwriting(p.read_bytes(), case["file"], case["buyer_gstin"], as_of=AS_OF)


@pytest.mark.parametrize("case", CASES, ids=[c["name"] for c in CASES])
def test_expected_decision(case):
    assert run(case).decision.decision == case["expected"]


def test_safe_invoice_has_term_sheet_and_low_score():
    r = run(CASES[0])
    assert r.risk.score <= 30 and r.term_sheet and "Net disbursement" in r.term_sheet


def test_confirmed_duplicate_rejected_even_if_score_low():
    r = run(CASES[1])
    assert r.duplicate.status == "CONFIRMED DUPLICATE"
    assert r.risk.score <= 30 and r.decision.decision == "REJECT"     # flag beats number


def test_gst_mismatch_flags():
    codes = {f.code for f in run(CASES[2]).risk.flags}
    assert {"BUYER_GSTIN_INVALID", "BUYER_GSTIN_MISMATCH"} <= codes


@pytest.mark.parametrize("idx", [4, 5])
def test_safe_failure_never_guesses(idx):
    r = run(CASES[idx])
    assert r.decision.decision == "REVIEW" and r.risk is None and r.rate.rate_pct is None
    assert "Manual review required" in r.report_markdown


def test_ocr_never_auto_approves():
    r = run(CASES[6])
    assert r.extraction.method == "OCR" and r.decision.decision != "APPROVE"


def test_gstin_checksum():
    g = "27AAKCS4821M1Z" + compute_checksum_char("27AAKCS4821M1Z")
    assert validate_gstin_format(g)[0]
    assert not validate_gstin_format(g[:-1] + ("0" if g[-1] != "0" else "1"))[0]
    assert not validate_gstin_format("123")[0] and not validate_gstin_format(None)[0]


def test_different_seller_same_number_is_possible_duplicate():
    inv = Invoice(invoice_number="KT/26-27/0188", seller_gstin="X", buyer_gstin="Y", total_amount=1.0, invoice_date="2026-11-01")
    assert check_duplicates(inv).status == "POSSIBLE DUPLICATE"


def test_text_file_input():
    txt = (b"Invoice No: T-100\nInvoice Date: 01-11-2026\nDue Date: 15-12-2026\nSeller: A Pvt Ltd\n"
           b"Seller GSTIN: 27AAKCS4821M1ZX\nBuyer: B Ltd\nBuyer GSTIN: 27AAACM1234D1ZX\nCurrency: INR\n"
           b"Total Invoice Amount: INR 1,000.00\n")
    ex = parse_invoice(txt, "x.txt")
    assert ex.complete and ex.invoice.total_amount == 1000.0 and ex.invoice.invoice_date == "2026-11-01"


def test_term_sheet_is_formal_letter_with_pdf():
    r = run(CASES[0])
    assert "Dear Sir / Madam" in r.term_sheet and "Yours faithfully" in r.term_sheet and "Ref:" in r.term_sheet
    assert "Rate build-up" in r.term_sheet and str(r.rate.rate_pct) in r.term_sheet
    assert r.term_sheet_pdf[:5] == b"%PDF-" and len(r.term_sheet_pdf) > 1500


def test_no_term_sheet_unless_approved():
    for i in (1, 2, 3, 4, 5, 6):
        assert run(CASES[i]).term_sheet is None


def test_cashflow_uses_six_month_ledger_and_prices_rate():
    from app.decision_engine import recommend_rate
    r = run(CASES[3])                                   # weak vendor: high simulated PD
    assert r.cashflow and r.cashflow["probability_of_default_pct"] > 50
    base_only = round(11.0 + r.risk.score * 0.1, 2)
    assert r.rate.indicative_rate_pct > base_only       # cash-flow premium applied
    assert recommend_rate(20, "APPROVE", 5.0).rate_pct == 13.0     # PD at free level: no premium
    assert recommend_rate(20, "APPROVE", 25.0).rate_pct == 14.0    # (25-5)*0.05 = +1.0
    assert recommend_rate(20, "APPROVE", 95.0).rate_pct == 16.0    # premium capped at 3.0
    assert recommend_rate(20, "APPROVE", None).rate_pct == 13.0    # no ledger: no premium
