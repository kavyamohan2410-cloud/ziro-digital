"""Invoice reading + field extraction.

Libraries and why:
  * pdfplumber  - best at pulling text out of digital PDFs while keeping line layout
                  (important for the line-item table).
  * pypdf       - lightweight backup if pdfplumber fails on a file.
  * pdf2image + pytesseract (Tesseract OCR) - only for SCANNED PDFs that have no text layer.

Extraction is deterministic regex. If a required field is not found we leave it
EMPTY (None) - we never guess - and the agent then fails safe to REVIEW.
"""
import io
import re
from datetime import datetime
from typing import Optional

from .models import ExtractionResult, Invoice, LineItem

REQUIRED_FIELDS = [
    "invoice_number", "invoice_date", "seller_name", "seller_gstin",
    "buyer_name", "buyer_gstin", "total_amount", "currency", "due_date",
]
MIN_TEXT_CHARS = 40   # below this we assume the PDF is scanned and try OCR

# ------------------------------------------------------------------ reading
def _text_pdfplumber(data: bytes) -> str:
    import pdfplumber
    with pdfplumber.open(io.BytesIO(data)) as pdf:
        return "\n".join((p.extract_text() or "") for p in pdf.pages)


def _text_pypdf(data: bytes) -> str:
    from pypdf import PdfReader
    reader = PdfReader(io.BytesIO(data))
    return "\n".join((p.extract_text() or "") for p in reader.pages)


def _text_ocr(data: bytes):
    from pdf2image import convert_from_bytes
    import pytesseract
    pages = convert_from_bytes(data, dpi=300)
    texts, confs = [], []
    for img in pages:
        texts.append(pytesseract.image_to_string(img, config="--psm 6"))
        d = pytesseract.image_to_data(img, output_type=pytesseract.Output.DICT)
        confs += [float(c) for c in d["conf"] if str(c) not in ("-1", "")]
    avg = sum(confs) / len(confs) if confs else 0.0
    return "\n".join(texts), avg


def read_document(data: bytes, filename: str):
    """Return (text, method, warnings)."""
    warnings = []
    if filename.lower().endswith(".txt"):
        try:
            return data.decode("utf-8"), "PLAIN_TEXT", warnings
        except UnicodeDecodeError:
            return "", "FAILED", ["Text file is not valid UTF-8"]

    text = ""
    try:
        text = _text_pdfplumber(data)
    except Exception as e:  # corrupted / not a pdf
        warnings.append(f"pdfplumber could not read the file ({type(e).__name__})")
        try:
            text = _text_pypdf(data)
        except Exception as e2:
            warnings.append(f"pypdf could not read the file ({type(e2).__name__})")

    if len(text.strip()) >= MIN_TEXT_CHARS:
        return text, "TEXT_LAYER", warnings

    # little/no text -> maybe a scan; try OCR
    try:
        ocr_text, conf = _text_ocr(data)
        if len(ocr_text.strip()) >= MIN_TEXT_CHARS:
            warnings.append(f"No text layer found; OCR used (average confidence {conf:.0f}%)")
            return ocr_text, "OCR", warnings
        warnings.append("OCR produced almost no text")
    except Exception as e:
        warnings.append(f"OCR failed ({type(e).__name__})")
    return text, "FAILED", warnings

# ------------------------------------------------------------------ helpers
def parse_date(s: Optional[str]) -> Optional[str]:
    if not s:
        return None
    s = s.strip().rstrip(".,")
    for fmt in ("%d-%m-%Y", "%d/%m/%Y", "%Y-%m-%d", "%d %b %Y", "%d %B %Y", "%d-%b-%Y"):
        try:
            return datetime.strptime(s, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return None


def parse_money(s: Optional[str]) -> Optional[float]:
    if not s:
        return None
    try:
        return float(s.replace(",", ""))
    except ValueError:
        return None


def _find(pattern: str, text: str, flags=re.I | re.M) -> Optional[str]:
    m = re.search(pattern, text, flags)
    return m.group(1).strip() if m else None

DATE_RX = r"(\d{1,2}[-/]\d{1,2}[-/]\d{4}|\d{4}-\d{2}-\d{2}|\d{1,2}[ -][A-Za-z]{3,9}[ -]\d{4})"
MONEY_RX = r"(?:INR|Rs\.?|₹)?\s*([\d,]+(?:\.\d{1,2})?)"

# ------------------------------------------------------------------ extraction
def extract_fields(text: str) -> Invoice:
    inv = Invoice()
    inv.invoice_number = _find(r"^Invoice\s*(?:No\.?|Number|#)[ \t]*[:\-]?[ \t]*([A-Z0-9][A-Z0-9\-/]{2,})", text)
    inv.invoice_date = parse_date(_find(rf"^Invoice\s*Date[ \t]*[:\-]?[ \t]*{DATE_RX}", text))
    inv.due_date = parse_date(_find(rf"^(?:Payment\s*)?Due\s*Date[ \t]*[:\-]?[ \t]*{DATE_RX}", text))
    inv.seller_name = _find(r"^Seller(?:\s*Name)?[ \t]*:[ \t]*(\S.*)$", text)
    inv.seller_gstin = _find(r"^Seller\s*GSTIN[ \t]*:[ \t]*([A-Za-z0-9]{6,20})", text)
    inv.buyer_name = _find(r"^Buyer(?:\s*Name)?[ \t]*:[ \t]*(\S.*)$", text)
    inv.buyer_gstin = _find(r"^Buyer\s*GSTIN[ \t]*:[ \t]*([A-Za-z0-9]{6,20})", text)
    if inv.seller_gstin:
        inv.seller_gstin = inv.seller_gstin.upper()
    if inv.buyer_gstin:
        inv.buyer_gstin = inv.buyer_gstin.upper()

    inv.total_amount = parse_money(_find(rf"^Total\s*Invoice\s*Amount[^:\n]*:[ \t]*{MONEY_RX}", text))
    inv.subtotal = parse_money(_find(rf"^Subtotal[^:\n]*:[ \t]*{MONEY_RX}", text))
    inv.tax_amount = parse_money(_find(rf"^Total\s*(?:GST|Tax)[^:\n]*:[ \t]*{MONEY_RX}", text))

    cur = _find(r"^Currency[ \t]*:[ \t]*([A-Za-z]{3})\b", text)
    inv.currency = cur.upper() if cur else None

    # line items: "1 Description 4819 500 40.00 20,000.00"
    row_rx = re.compile(r"^\s*\d+\s+(.+?)\s+(\d{4,8})\s+([\d.,]+)\s+([\d,]+\.\d{2})\s+([\d,]+\.\d{2})\s*$", re.M)
    for m in row_rx.finditer(text):
        inv.line_items.append(LineItem(m.group(1).strip(), m.group(2), parse_money(m.group(3)),
                                       parse_money(m.group(4)), parse_money(m.group(5))))

    for label, key in [("PO Number", "po_number"), ("Place of Supply", "place_of_supply"),
                       ("Payment Terms", "payment_terms"), ("Bank Details", "bank_details")]:
        v = _find(rf"^{label}[ \t]*:[ \t]*(\S.*)$", text)
        if v:
            inv.other_details[key] = v
    return inv


def parse_invoice(data: bytes, filename: str) -> ExtractionResult:
    text, method, warnings = read_document(data, filename)
    if method == "FAILED":
        return ExtractionResult(Invoice(), "FAILED", "LOW", list(REQUIRED_FIELDS),
                                warnings + ["Document could not be read at all"], "")
    inv = extract_fields(text)
    missing = [f for f in REQUIRED_FIELDS if not getattr(inv, f)]
    if not inv.line_items:
        warnings.append("No line items could be extracted")
    confidence = "LOW" if missing else ("MEDIUM" if method == "OCR" else "HIGH")
    return ExtractionResult(inv, method, confidence, missing, warnings, text[:1500])
