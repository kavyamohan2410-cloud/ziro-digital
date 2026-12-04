"""OPTIONAL EXTRA CREDIT: simulated 6-month cash-flow default probability.

*** SIMULATED DEMO MODEL - NOT A REAL FINANCIAL PREDICTION. ***
It uses fake bank-ledger data and a hand-written formula, and it does NOT change the
main 0-100 risk score or the decision. It is shown as extra information only.
"""
import json
import statistics
from typing import Optional

from .config import DATA_DIR


def estimate_default_probability(seller_gstin: str, late_rate: float = 0.0, defaults: int = 0) -> Optional[dict]:
    with open(DATA_DIR / "bank_ledger.json", encoding="utf-8") as f:
        ledger = json.load(f)["ledgers"].get(seller_gstin)
    if not ledger:
        return None
    months = ledger["months"]
    credits = [m["credits"] for m in months]
    debits = [m["debits"] for m in months]
    avg_credit, avg_debit = statistics.mean(credits), statistics.mean(debits)
    volatility = statistics.pstdev(credits) / avg_credit
    avg_balance = statistics.mean(m["avg_balance"] for m in months)
    neg_days = sum(m["negative_balance_days"] for m in months)
    burn = avg_debit / avg_credit

    parts = [("Base probability", 2.0),
             ("Cash-flow volatility", round(volatility * 20, 1)),
             ("Negative-balance days", round(neg_days * 0.5, 1)),
             ("Spending vs income", round(max(0.0, burn - 0.80) * 30, 1)),
             ("Late repayment rate", round(late_rate * 20, 1)),
             ("Past defaults", defaults * 5.0)]
    pd = round(min(95.0, sum(p for _, p in parts)), 1)
    return {
        "label": "SIMULATED DEMO MODEL - not a real prediction",
        "probability_of_default_pct": pd,
        "metrics": {
            "avg_monthly_credits": round(avg_credit), "avg_monthly_debits": round(avg_debit),
            "avg_balance": round(avg_balance), "credit_volatility": round(volatility, 3),
            "negative_balance_days_6m": neg_days, "debit_to_credit_ratio": round(burn, 2),
        },
        "components": parts,
    }
