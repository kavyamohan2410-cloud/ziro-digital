"""Generates ALL mock data + sample invoice PDFs. Run:  python scripts/generate_mock_data.py
Everything here is FAKE (invented companies, GSTINs, history). GSTINs are structurally valid
(they pass the real checksum maths) but do not belong to real businesses."""
import json
import sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from app.gst_validator import compute_checksum_char  # noqa: E402

DATA, SAMPLES = ROOT / "data", ROOT / "sample_invoices"


def gstin(state, pan, entity="1"):
    base = f"{state}{pan}{entity}Z"
    return base + compute_checksum_char(base)


# ------------------------------------------------------------------ parties
P = {
    "sunrise": ("Sunrise Packaging Pvt Ltd", gstin("27", "AAKCS4821M"), "ACTIVE", 6),
    "kaveri": ("Kaveri Textiles Pvt Ltd", gstin("29", "AABCK7712F"), "ACTIVE", 6),
    "northstar": ("Northstar Components LLP", gstin("33", "AAEFN3390Q"), "ACTIVE", 5),
    "delta": ("Delta Traders", gstin("07", "AAHPD5521L"), "ACTIVE", 4),
    "meridian": ("Meridian Retail Ltd", gstin("27", "AAACM1234D"), "ACTIVE", 6),
    "orion": ("Orion Auto Parts Ltd", gstin("29", "AABCO5678E"), "ACTIVE", 6),
    "bluewave": ("Bluewave Electronics Pvt Ltd", gstin("24", "AACCB9012H"), "ACTIVE", 5),
    "cityline": ("Cityline Distributors Pvt Ltd", gstin("06", "AADCC3456K"), "ACTIVE", 6),
    "himalaya": ("Himalaya Foods Pvt Ltd", gstin("07", "AAECH7890N"), "ACTIVE", 6),
    "zenith": ("Zenith Mart Pvt Ltd", gstin("19", "AABCZ2468R"), "SUSPENDED", 2),
    "apex": ("Apex Wholesale Pvt Ltd", gstin("09", "AABCA1357J"), "CANCELLED", 0),
    "shadow": ("Shadow Exports Pvt Ltd", gstin("27", "AABCS9753L"), "HIGH_RISK", 3),
}
G = {k: v[1] for k, v in P.items()}
N = {k: v[0] for k, v in P.items()}

gst_records = {}
for k, (name, g, status, ontime) in P.items():
    gst_records[g] = {"legal_name": name, "status": status, "state_code": g[:2],
                      "returns_filed_on_time_last_6": ontime,
                      "note": "MOCK record - fictional business, not from the real GST portal"}
(DATA / "gst_records.json").write_text(json.dumps(
    {"_disclaimer": "MOCK DATA - not from the real GST portal", "records": gst_records}, indent=2))


# ------------------------------------------------------------------ repayment history
def history(prefix, start, rows):
    """rows: (amount, paid_offset_days or None=default)."""
    out = []
    for i, (amt, off) in enumerate(rows):
        due = start + timedelta(days=35 * i)
        rec = {"invoice_no": f"{prefix}-H{i + 1:02d}", "amount": amt, "due_date": due.isoformat()}
        if off is None:
            rec.update(paid_date=None, status="DEFAULTED")
        else:
            rec.update(paid_date=(due + timedelta(days=off)).isoformat(), status="PAID")
        out.append(rec)
    return out

s0 = date(2025, 11, 1)
vendors = {
    G["sunrise"]: {"vendor_name": N["sunrise"], "history": history("SPK", s0, [
        (198400, -2), (301500, 0), (142000, -5), (275900, -1), (225000, 0), (260000, -3),
        (210000, 0), (245500, -4), (190000, -1), (285000, 0), (232000, -2), (255000, 0)])},
    G["kaveri"]: {"vendor_name": N["kaveri"], "history": history("KT", s0, [
        (510000, 0), (462000, -2), (498000, 4), (530000, -1), (475000, 0),
        (505000, -3), (520000, 0), (488000, -2), (515000, 0), (470000, -1)])},
    G["northstar"]: {"vendor_name": N["northstar"], "history": history("NSC", s0, [
        (350000, 0), (310000, -1), (330000, 3), (365000, 0), (298000, -2), (342000, 0), (320000, -1), (355000, 0)])},
    G["delta"]: {"vendor_name": N["delta"], "history": history("DLT", s0, [
        (140000, 18), (155000, 0), (120000, 32), (160000, None), (135000, 25), (150000, 41),
        (145000, None), (130000, 0), (158000, 22), (142000, 5)])},
}
(DATA / "repayment_history.json").write_text(json.dumps(
    {"_disclaimer": "MOCK DATA", "vendors": vendors}, indent=2))

# ------------------------------------------------------------------ funded invoices
def f(num, seller, buyer, amount, inv_date, funded):
    return {"invoice_number": num, "seller_gstin": G[seller], "seller_name": N[seller], "buyer_gstin": G[buyer],
            "amount": amount, "invoice_date": inv_date, "funded_on": funded, "status": "FUNDED"}

funded = [
    f("SPK/2026/0198", "sunrise", "meridian", 198400.00, "2026-05-10", "2026-05-12"),
    f("SPK/2026/0204", "sunrise", "meridian", 301500.00, "2026-06-14", "2026-06-16"),
    f("SPK/2026/0211", "sunrise", "himalaya", 142000.00, "2026-07-20", "2026-07-22"),
    f("SPK/2026/0220", "sunrise", "meridian", 275900.00, "2026-09-02", "2026-09-04"),
    f("KT/26-27/0150", "kaveri", "orion", 498000.00, "2026-08-11", "2026-08-13"),
    f("KT/26-27/0188", "kaveri", "orion", 531000.00, "2026-10-15", "2026-10-17"),   # <- duplicate test target
    f("NSC-2026-071", "northstar", "bluewave", 330000.00, "2026-09-18", "2026-09-20"),
    f("NSC-2026-079", "northstar", "bluewave", 365000.00, "2026-10-21", "2026-10-23"),
    f("DLT-0457", "delta", "cityline", 135000.00, "2026-08-02", "2026-08-04"),
    f("DLT-0466", "delta", "cityline", 158000.00, "2026-09-25", "2026-09-27"),
    f("INV-88213", "shadow", "meridian", 87500.00, "2026-10-05", "2026-10-07"),
]
(DATA / "funded_invoices.json").write_text(json.dumps(
    {"_disclaimer": "MOCK DATA - previously funded invoices", "invoices": funded}, indent=2))

# ------------------------------------------------------------------ bank ledger (6 months)
def ledger(rows):
    months = ["2026-06", "2026-07", "2026-08", "2026-09", "2026-10", "2026-11"]
    return {"months": [dict(month=m, credits=c, debits=d, avg_balance=b, negative_balance_days=n)
                       for m, (c, d, b, n) in zip(months, rows)]}

ledgers = {
    G["sunrise"]: ledger([(1250000, 1020000, 420000, 0), (1310000, 1100000, 445000, 0), (1190000, 980000, 410000, 0),
                          (1280000, 1050000, 430000, 0), (1340000, 1120000, 455000, 0), (1300000, 1080000, 440000, 0)]),
    G["kaveri"]: ledger([(2400000, 2050000, 610000, 0), (2250000, 2000000, 580000, 0), (2500000, 2150000, 640000, 0),
                         (2350000, 2100000, 600000, 1), (2450000, 2120000, 620000, 0), (2380000, 2080000, 605000, 0)]),
    G["northstar"]: ledger([(1700000, 1450000, 380000, 0), (1620000, 1400000, 360000, 1), (1750000, 1500000, 390000, 0),
                            (1680000, 1470000, 370000, 0), (1800000, 1520000, 400000, 0), (1710000, 1480000, 375000, 0)]),
    G["delta"]: ledger([(820000, 790000, 60000, 4), (540000, 610000, 20000, 9), (910000, 880000, 45000, 6),
                        (480000, 560000, 10000, 12), (760000, 770000, 30000, 7), (430000, 520000, 8000, 14)]),
}
(DATA / "bank_ledger.json").write_text(json.dumps(
    {"_disclaimer": "SIMULATED bank ledger data", "ledgers": ledgers}, indent=2))

# ------------------------------------------------------------------ invoice PDFs
from reportlab.lib import colors  # noqa: E402
from reportlab.lib.pagesizes import A4  # noqa: E402
from reportlab.lib.styles import getSampleStyleSheet  # noqa: E402
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle  # noqa: E402


def make_invoice_pdf(path, inv, omit=()):
    """inv: dict. Fields in `omit` are left out of the document entirely."""
    st = getSampleStyleSheet()["Normal"]
    items = inv["items"]
    subtotal = sum(q * r for _, _, q, r in items)
    gst = round(subtotal * 0.18, 2)
    total = inv.get("total_override", subtotal + gst)
    lines = [("Invoice No", inv["no"]), ("Invoice Date", inv["date"]), ("Due Date", inv["due"]),
             ("Seller", inv["seller_name"]), ("Seller GSTIN", inv["seller_gstin"]),
             ("Buyer", inv["buyer_name"]), ("Buyer GSTIN", inv["buyer_gstin"]),
             ("PO Number", inv.get("po", "PO-2026-1001")), ("Place of Supply", inv.get("pos", "Maharashtra")),
             ("Payment Terms", inv.get("terms", "Net 45 days")), ("Currency", "INR")]
    doc = SimpleDocTemplate(str(path), pagesize=A4)
    story = [Paragraph("<b>TAX INVOICE</b>", getSampleStyleSheet()["Title"]),
             Paragraph("(Sample invoice for demo - fictional parties)", st), Spacer(1, 8)]
    for k, v in lines:
        if k not in omit:
            story.append(Paragraph(f"{k}: {v}", st))
    story.append(Spacer(1, 10))
    rows = [["#", "Description", "HSN", "Qty", "Rate", "Amount"]]
    for i, (desc, hsn, q, r) in enumerate(items, 1):
        rows.append([str(i), desc, hsn, f"{q}", f"{r:,.2f}", f"{q * r:,.2f}"])
    t = Table(rows)
    t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.5, colors.grey), ("BACKGROUND", (0, 0), (-1, 0), colors.lightgrey)]))
    story += [t, Spacer(1, 10), Paragraph(f"Subtotal: INR {subtotal:,.2f}", st),
              Paragraph(f"CGST (9%): INR {gst / 2:,.2f}", st), Paragraph(f"SGST (9%): INR {gst / 2:,.2f}", st),
              Paragraph(f"Total GST: INR {gst:,.2f}", st)]
    if "total" not in omit:
        story.append(Paragraph(f"Total Invoice Amount: INR {total:,.2f}", st))
    doc.build(story)
    return subtotal, gst, total


SAMPLES.mkdir(exist_ok=True)
# 1 safe
make_invoice_pdf(SAMPLES / "safe_invoice.pdf", dict(
    no="SPK/2026/0231", date="25-11-2026", due="09-01-2027", seller_name=N["sunrise"], seller_gstin=G["sunrise"],
    buyer_name=N["meridian"], buyer_gstin=G["meridian"],
    items=[("Corrugated shipping boxes 5-ply", "4819", 2000, 55.00), ("Printed mono cartons", "4819", 1500, 60.00)]))
# 2 duplicate (same no/seller/amount as funded KT/26-27/0188)
make_invoice_pdf(SAMPLES / "duplicate_invoice.pdf", dict(
    no="KT/26-27/0188", date="15-10-2026", due="29-11-2026", seller_name=N["kaveri"], seller_gstin=G["kaveri"],
    buyer_name=N["orion"], buyer_gstin=G["orion"],
    items=[("Cotton seat-cover fabric", "5208", 3000, 100.00), ("Polyester lining fabric", "5407", 1500, 100.00)]))
# 3 GST mismatch: buyer GSTIN on invoice has a wrong checksum character
bad = G["bluewave"][:-1] + ("A" if G["bluewave"][-1] != "A" else "B")
make_invoice_pdf(SAMPLES / "gst_mismatch_invoice.pdf", dict(
    no="NSC-2026-094", date="20-11-2026", due="04-01-2027", seller_name=N["northstar"], seller_gstin=G["northstar"],
    buyer_name=N["bluewave"], buyer_gstin=bad,
    items=[("Aluminium heat-sink assembly", "7616", 800, 250.00), ("Control PCB housing", "8538", 600, 200.00)]))
# 4 poor repayment history
make_invoice_pdf(SAMPLES / "poor_repayment_invoice.pdf", dict(
    no="DLT-0481", date="22-11-2026", due="06-01-2027", seller_name=N["delta"], seller_gstin=G["delta"],
    buyer_name=N["cityline"], buyer_gstin=G["cityline"],
    items=[("Assorted FMCG cartons", "2106", 1000, 90.00), ("Packaged snacks (case)", "1905", 600, 100.00)]))
# 5 incomplete: no buyer GSTIN, no due date, no total
make_invoice_pdf(SAMPLES / "incomplete_invoice.pdf", dict(
    no="UNK-0009", date="18-11-2026", due="", seller_name="Unknown Fabricators", seller_gstin=G["sunrise"],
    buyer_name=N["meridian"], buyer_gstin="",
    items=[("Steel brackets", "7326", 100, 500.00)]), omit=("Due Date", "Buyer GSTIN", "total"))
# 6 corrupted: a truncated PDF
data = (SAMPLES / "safe_invoice.pdf").read_bytes()
(SAMPLES / "corrupted_invoice.pdf").write_bytes(data[: len(data) // 3] + b"\x00\xff garbage")
# 7 scanned (image-only) copy of the safe invoice -> forces the OCR path
try:
    from pdf2image import convert_from_path
    pages = convert_from_path(str(SAMPLES / "safe_invoice.pdf"), dpi=200)
    pages[0].convert("RGB").save(SAMPLES / "scanned_safe_invoice.pdf", "PDF", resolution=200)
except Exception as e:
    print("Skipping scanned sample:", e)

# test-case manifest used by the UI and the tests
cases = [
    {"name": "1. Safe invoice", "file": "safe_invoice.pdf", "buyer_gstin": G["meridian"], "expected": "APPROVE"},
    {"name": "2. Duplicate invoice", "file": "duplicate_invoice.pdf", "buyer_gstin": G["orion"], "expected": "REJECT"},
    {"name": "3. GST mismatch", "file": "gst_mismatch_invoice.pdf", "buyer_gstin": G["bluewave"], "expected": "REVIEW"},
    {"name": "4. Poor repayment history", "file": "poor_repayment_invoice.pdf", "buyer_gstin": G["cityline"], "expected": "REJECT"},
    {"name": "5. Incomplete invoice (safe failure)", "file": "incomplete_invoice.pdf", "buyer_gstin": "", "expected": "REVIEW"},
    {"name": "6. Corrupted PDF (safe failure)", "file": "corrupted_invoice.pdf", "buyer_gstin": "", "expected": "REVIEW"},
    {"name": "7. Scanned invoice (OCR path)", "file": "scanned_safe_invoice.pdf", "buyer_gstin": G["meridian"], "expected": "REVIEW"},
]
(DATA / "test_cases.json").write_text(json.dumps(cases, indent=2))
print("Mock data + sample invoices written.")
