"""Plain data containers passed between the agent's steps."""
from dataclasses import dataclass, field, asdict
from typing import Optional


@dataclass
class LineItem:
    description: str
    hsn: Optional[str]
    quantity: float
    unit_price: float
    amount: float


@dataclass
class Invoice:
    invoice_number: Optional[str] = None
    invoice_date: Optional[str] = None          # ISO yyyy-mm-dd
    seller_name: Optional[str] = None
    seller_gstin: Optional[str] = None
    buyer_name: Optional[str] = None
    buyer_gstin: Optional[str] = None
    total_amount: Optional[float] = None
    currency: Optional[str] = None
    subtotal: Optional[float] = None
    tax_amount: Optional[float] = None
    due_date: Optional[str] = None
    line_items: list = field(default_factory=list)
    other_details: dict = field(default_factory=dict)


@dataclass
class ExtractionResult:
    invoice: Invoice
    method: str                  # TEXT_LAYER | OCR | PLAIN_TEXT | FAILED
    confidence: str              # HIGH | MEDIUM | LOW
    missing_fields: list
    warnings: list
    raw_text_preview: str = ""

    @property
    def complete(self) -> bool:
        return not self.missing_fields and self.method != "FAILED"


@dataclass
class GstinCheck:
    gstin: Optional[str]
    format_valid: bool
    format_reason: str
    record_found: bool
    status: str                  # ACTIVE/SUSPENDED/CANCELLED/HIGH_RISK/NOT_FOUND/INVALID_FORMAT
    registered_name: Optional[str] = None
    filings_on_time_last_6: Optional[int] = None
    note: str = ""


@dataclass
class DuplicateCheckLine:
    check: str
    matched: bool
    detail: str


@dataclass
class DuplicateReport:
    status: str                  # NO DUPLICATE | POSSIBLE DUPLICATE | CONFIRMED DUPLICATE
    checks: list
    matched_records: list
    best_similarity: float
    explanation: str


@dataclass
class RepaymentSummary:
    history_found: bool
    total_invoices: int = 0
    on_time: int = 0
    late: int = 0
    defaults: int = 0
    avg_days_late: float = 0.0
    avg_invoice_amount: float = 0.0
    source: str = ""


@dataclass
class Flag:
    code: str
    severity: str                # INFO | WARNING | CRITICAL
    message: str
    forces: Optional[str] = None  # None | "REVIEW" | "REJECT"


@dataclass
class RiskItem:
    category: str
    name: str
    points: float
    max_points: float
    reason: str


@dataclass
class RiskResult:
    items: list
    category_totals: dict
    score: int
    flags: list


@dataclass
class Decision:
    decision: str                # APPROVE | REVIEW | REJECT
    score_based: str
    rules_fired: list
    explanation: str


@dataclass
class RateRecommendation:
    applicable: bool
    rate_pct: Optional[float]
    indicative_rate_pct: Optional[float]
    explanation: str
    components: list = field(default_factory=list)   # [(label, % p.a.)] rate build-up


@dataclass
class UnderwritingResult:
    extraction: ExtractionResult
    seller_gst: Optional[GstinCheck] = None
    buyer_gst: Optional[GstinCheck] = None
    entered_buyer_gst: Optional[GstinCheck] = None
    duplicate: Optional[DuplicateReport] = None
    repayment: Optional[RepaymentSummary] = None
    risk: Optional[RiskResult] = None
    decision: Optional[Decision] = None
    rate: Optional[RateRecommendation] = None
    cashflow: Optional[dict] = None
    term_sheet: Optional[str] = None
    term_sheet_pdf: Optional[bytes] = None
    report_markdown: str = ""
    llm_summary: Optional[str] = None
    audit_trail: list = field(default_factory=list)

    def to_dict(self):
        return asdict(self)
