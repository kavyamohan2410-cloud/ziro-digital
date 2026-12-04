"""EXTRA CREDIT: auto-generated formal term sheet LETTER (only for APPROVE cases).

Returns the letter as markdown (shown in the UI) and as a PDF (reportlab, already a dependency).
Both are rendered from the same numbers so they can never disagree.
The interest rate is the dynamic rate from decision_engine.recommend_rate
(base + risk-score loading + simulated cash-flow loading).

*** DEMO ONLY: fictional lender, simulated rates, not a legal offer. ***
"""
import io
from datetime import date, timedelta
from typing import Optional
from xml.sax.saxutils import escape

from . import config as C

CONDITIONS = [
    "The Buyer acknowledges the invoice and the assignment of the receivable in our favour.",
    "The original invoice, purchase order and proof of delivery are verified by us.",
    "There is no change in the GST registration status of the Seller or the Buyer before disbursement.",
    "The invoice has not been funded elsewhere (re-checked on the disbursement date).",
]


def _terms(inv, rate_pct, as_of, components, risk_score, pd_pct):
    approved = round(inv.total_amount * C.ADVANCE_RATE_PCT / 100, 2)
    tenure = max((date.fromisoformat(inv.due_date) - as_of).days, 1)
    charge = round(approved * rate_pct / 100 * tenure / 365, 2)
    fee = round(approved * C.PROCESSING_FEE_PCT / 100, 2)
    net = round(approved - charge - fee, 2)
    cur = inv.currency
    m = lambda v: f"{cur} {v:,.2f}"
    ref = f"TS/{''.join(ch for ch in inv.invoice_number if ch.isalnum())}/{as_of:%Y%m%d}"
    rows = [
        ("Facility", "Invoice discounting (single invoice)"),
        ("Seller / Vendor", f"{inv.seller_name} (GSTIN {inv.seller_gstin})"),
        ("Buyer / Debtor", f"{inv.buyer_name} (GSTIN {inv.buyer_gstin})"),
        ("Invoice", f"{inv.invoice_number} dated {inv.invoice_date}"),
        ("Invoice amount", m(inv.total_amount)),
        ("Approved advance", f"{m(approved)} ({C.ADVANCE_RATE_PCT:.0f}% advance rate)"),
        ("Discounting rate", f"{rate_pct}% per annum (risk-based, see build-up below)"),
        ("Tenure", f"{tenure} days ({as_of.isoformat()} to {inv.due_date})"),
        ("Discount charge", m(charge)),
        ("Processing fee", f"{m(fee)} ({C.PROCESSING_FEE_PCT}%)"),
        ("Net disbursement to Seller", m(net)),
        ("Repayment", f"Buyer pays {C.LENDER_NAME} directly on {inv.due_date}"),
        ("Offer valid until", (as_of + timedelta(days=C.TERM_SHEET_VALIDITY_DAYS)).isoformat()),
    ]
    build = [(lbl, f"{v:g}%") for lbl, v in components] + [("Total discounting rate", f"{rate_pct}% p.a.")]
    basis = f"The rate reflects an internal risk score of {risk_score}/100"
    basis += (f" and a simulated cash-flow default probability of {pd_pct}%." if pd_pct is not None
              else " (no bank-ledger data was available, so no cash-flow loading was applied).")
    return dict(ref=ref, date=as_of.strftime("%d %B %Y"), rows=rows, build=build, basis=basis,
                seller=inv.seller_name, gstin=inv.seller_gstin, buyer=inv.buyer_name,
                invno=inv.invoice_number, valid=rows[-1][1])


def _markdown(t) -> str:
    L = [f"# {C.LENDER_NAME}", "### TERM SHEET / SANCTION LETTER  *(DEMO - NOT A LEGAL OFFER)*", "",
         f"**Ref:** {t['ref']}  \n**Date:** {t['date']}", "",
         f"To,  \nThe Authorised Signatory  \n**{t['seller']}**  \nGSTIN: {t['gstin']}", "",
         f"**Subject: Invoice discounting facility against Invoice {t['invno']} raised on {t['buyer']}**", "",
         "Dear Sir / Madam,", "",
         f"With reference to your request, we are pleased to offer the invoice discounting facility described "
         f"below, subject to the conditions in this letter.", "",
         "| Term | Detail |", "|---|---|"]
    L += [f"| {a} | {b} |" for a, b in t["rows"]]
    L += ["", "**Rate build-up**", "", t["basis"], "", "| Component | % p.a. |", "|---|---|"]
    L += [f"| {a} | {b} |" for a, b in t["build"]]
    L += ["", "**Conditions precedent**"] + [f"{i}. {c}" for i, c in enumerate(CONDITIONS, 1)]
    L += ["", f"This offer lapses if not accepted in writing on or before {t['valid']}. To accept, please sign and "
              "return a copy of this letter.", "",
          "Yours faithfully,  \nFor " + C.LENDER_NAME + "  \n*Authorised Signatory (system-generated, unsigned)*", "",
          "**Acceptance**  \nWe accept the above terms.  \nFor " + t["seller"] + "  \nName / Signature / Date: ____________________", "",
          "*All names, rates, fees and limits are SIMULATED demo values, not actual NBFC terms.*", ""]
    return "\n".join(L)


def _pdf(t) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    ss = getSampleStyleSheet()
    body = ParagraphStyle("b", parent=ss["Normal"], fontSize=10, leading=14)
    small = ParagraphStyle("s", parent=body, fontSize=8, textColor=colors.grey)
    h1 = ParagraphStyle("h1", parent=ss["Title"], fontSize=16, spaceAfter=2)
    sub = ParagraphStyle("sub", parent=body, alignment=1, textColor=colors.HexColor("#555555"))
    bold = ParagraphStyle("bold", parent=body, fontName="Helvetica-Bold")
    P = lambda x, st=body: Paragraph(x, st)

    def table(rows, head, widths):
        data = [[P(f"<b>{escape(h)}</b>") for h in head]] + [[P(escape(a)), P(escape(b))] for a, b in rows]
        tb = Table(data, colWidths=widths, repeatRows=1)
        tb.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e8eef5")),
                                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#b8c2cc")),
                                ("VALIGN", (0, 0), (-1, -1), "TOP")]))
        return tb

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm, topMargin=18 * mm,
                            bottomMargin=18 * mm, title=f"Term sheet {t['ref']}", author=C.LENDER_NAME)
    S = [P(escape(C.LENDER_NAME), h1), P("TERM SHEET / SANCTION LETTER (DEMO - NOT A LEGAL OFFER)", sub), Spacer(1, 8),
         P(f"<b>Ref:</b> {escape(t['ref'])}<br/><b>Date:</b> {t['date']}"), Spacer(1, 8),
         P(f"To,<br/>The Authorised Signatory<br/><b>{escape(t['seller'])}</b><br/>GSTIN: {escape(t['gstin'])}"), Spacer(1, 8),
         P(f"<b>Subject: Invoice discounting facility against Invoice {escape(t['invno'])} raised on {escape(t['buyer'])}</b>"),
         Spacer(1, 6), P("Dear Sir / Madam,"), Spacer(1, 4),
         P("With reference to your request, we are pleased to offer the invoice discounting facility described below, "
           "subject to the conditions in this letter."), Spacer(1, 6),
         table(t["rows"], ("Term", "Detail"), [50 * mm, 120 * mm]), Spacer(1, 8),
         P("Rate build-up", bold), P(escape(t["basis"])), Spacer(1, 3),
         table(t["build"], ("Component", "% p.a."), [120 * mm, 50 * mm]), Spacer(1, 8),
         P("Conditions precedent", bold)]
    S += [P(f"{i}. {escape(c)}") for i, c in enumerate(CONDITIONS, 1)]
    S += [Spacer(1, 6), P(f"This offer lapses if not accepted in writing on or before {t['valid']}. "
                          "To accept, please sign and return a copy of this letter."), Spacer(1, 10),
          P(f"Yours faithfully,<br/>For {escape(C.LENDER_NAME)}<br/><i>Authorised Signatory (system-generated, unsigned)</i>"),
          Spacer(1, 14), P("Acceptance", bold), P(f"We accept the above terms.<br/>For {escape(t['seller'])}"), Spacer(1, 16),
          P("Name / Signature / Date: ______________________________"), Spacer(1, 10),
          P("All names, rates, fees and limits are SIMULATED demo values, not actual NBFC terms.", small)]
    doc.build(S)
    return buf.getvalue()


def generate_term_sheet(inv, rate_pct: float, as_of: date, components: Optional[list] = None,
                        risk_score: Optional[int] = None, pd_pct: Optional[float] = None):
    """Return (markdown_letter, pdf_bytes)."""
    t = _terms(inv, rate_pct, as_of, components or [("Base rate", rate_pct)], risk_score, pd_pct)
    return _markdown(t), _pdf(t)
