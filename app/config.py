"""All tunable numbers live here, so the scoring is transparent and easy to explain.

EVERYTHING in this project is a DEMO / SIMULATION. Rates, limits and weights are
illustrative and are not real NBFC policy or market rates.
"""
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
SAMPLE_DIR = BASE_DIR / "sample_invoices"

# ---------------------------------------------------------------- risk model
# Five categories, maximum points add up to exactly 100.
MAX_POINTS = {
    "GST": 30,          # seller 15 + buyer 15
    "DUPLICATE": 25,
    "REPAYMENT": 25,
    "ANOMALY": 10,
    "MISMATCH": 10,
}

# GST points for ONE party (max 15)
GST_PARTY_POINTS = {
    "INVALID_FORMAT": 15,
    "NOT_FOUND": 7,        # structurally valid but no mock record
    "ACTIVE": 0,
    "HIGH_RISK": 10,
    "SUSPENDED": 12,
    "CANCELLED": 15,
}
GST_POOR_FILING_POINTS = 3         # ACTIVE but <=3 of last 6 returns filed on time
GST_POOR_FILING_THRESHOLD = 3

DUPLICATE_POINTS = {"NO DUPLICATE": 0, "POSSIBLE DUPLICATE": 12, "CONFIRMED DUPLICATE": 25}

# Repayment (max 25)
LATE_FREQUENCY_MAX = 8      # late_rate * 16, capped at 8
DAYS_LATE_MAX = 4           # avg days late / 7.5, capped at 4
DEFAULT_POINTS_EACH = 7
DEFAULT_MAX = 13
NO_HISTORY_POINTS = 10
MIN_HISTORY_RECORDS = 3

# Anomaly (max 10)
AMOUNT_3X_POINTS = 5
AMOUNT_5X_POINTS = 8
TOTALS_MISMATCH_POINTS = 5
LONG_TENOR_DAYS = 90
LONG_TENOR_POINTS = 3
DUE_BEFORE_INVOICE_POINTS = 5

# Mismatch (max 10)
BUYER_GSTIN_MISMATCH_POINTS = 6
NAME_MISMATCH_POINTS = 4    # per party
SELF_BILLING_POINTS = 10
NAME_SIMILARITY_MIN = 0.80

# ---------------------------------------------------------------- decisions
APPROVE_MAX_SCORE = 30      # score 0-30  -> APPROVE (if no flag forces more)
REVIEW_MAX_SCORE = 60       # score 31-60 -> REVIEW ; 61+ -> REJECT
AUTO_APPROVE_LIMIT_INR = 1_000_000   # bigger tickets always need a human
REJECT_DEFAULT_COUNT = 2

# ---------------------------------------------------------------- pricing (DEMO)
BASE_RATE_PCT = 11.0        # simulated base annual rate
RATE_PER_RISK_POINT = 0.10  # +0.10% per risk point  (score 30 -> 14%)
CASHFLOW_PD_FREE_PCT = 5.0       # simulated cash-flow default probability up to this level adds no rate premium
CASHFLOW_PD_LOADING_PER_PT = 0.05  # +0.05% p.a. for every PD percentage point above the free level
CASHFLOW_PD_LOADING_MAX = 3.0    # cap on the cash-flow premium (% p.a.)
PROCESSING_FEE_PCT = 1.0
ADVANCE_RATE_PCT = 85.0     # share of invoice amount advanced (term sheet)
TERM_SHEET_VALIDITY_DAYS = 7

LENDER_NAME = "Demo Finance NBFC Ltd (fictional)"   # appears on the term sheet letter

# ---------------------------------------------------------------- duplicates
AMOUNT_TOLERANCE_PCT = 0.5
SIMILARITY_THRESHOLD = 0.90
SIM_WEIGHTS = {"seller": 0.25, "buyer": 0.25, "amount": 0.30, "date": 0.10, "number": 0.10}
