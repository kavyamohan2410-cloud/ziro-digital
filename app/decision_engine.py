"""Credit decision + demo discounting rate. Pure rules, fully reproducible."""
from . import config as C
from .models import Decision, RateRecommendation

ORDER = {"APPROVE": 0, "REVIEW": 1, "REJECT": 2}


def decide(risk, extraction) -> Decision:
    score = risk.score
    score_based = ("APPROVE" if score <= C.APPROVE_MAX_SCORE
                   else "REVIEW" if score <= C.REVIEW_MAX_SCORE else "REJECT")
    final = score_based
    rules = [f"Score {score}/100 falls in the {score_based} band "
             f"(0-{C.APPROVE_MAX_SCORE} APPROVE, {C.APPROVE_MAX_SCORE + 1}-{C.REVIEW_MAX_SCORE} REVIEW, "
             f"{C.REVIEW_MAX_SCORE + 1}-100 REJECT)."]
    for f in risk.flags:
        if f.forces and ORDER[f.forces] > ORDER[final]:
            final = f.forces
        if f.forces:
            rules.append(f"Flag {f.code} forces at least {f.forces}: {f.message}")
    if extraction.method == "OCR" and ORDER[final] < 1:
        final = "REVIEW"
        rules.append("Invoice was read by OCR (scanned) - OCR can misread digits, so a human must verify. Forces at least REVIEW.")
    if extraction.confidence == "LOW" and ORDER[final] < 1:
        final = "REVIEW"
        rules.append("Extraction confidence is LOW. Forces REVIEW.")

    if final == "APPROVE":
        why = "No critical flags fired and the risk score is in the low band."
    elif final == "REVIEW":
        why = "A human underwriter must verify before funding: the score is medium and/or a flag needs verification."
    else:
        why = "Rejected automatically: a critical fraud / credit flag fired or the score is in the high band."
    if final != score_based:
        why += f" (The score alone said {score_based}, but a flag overrode it to {final} - flags beat the number.)"
    return Decision(final, score_based, rules, why)


def recommend_rate(score: int, decision: str, pd_pct: float = None) -> RateRecommendation:
    """Dynamic simulated rate = base + risk-score loading + cash-flow loading (if a ledger exists)."""
    risk_load = round(score * C.RATE_PER_RISK_POINT, 2)
    cf_load = 0.0
    if pd_pct is not None:
        cf_load = round(min(C.CASHFLOW_PD_LOADING_MAX,
                            max(0.0, pd_pct - C.CASHFLOW_PD_FREE_PCT) * C.CASHFLOW_PD_LOADING_PER_PT), 2)
    rate = round(C.BASE_RATE_PCT + risk_load + cf_load, 2)
    comps = [("Base rate", C.BASE_RATE_PCT), (f"Risk-score loading ({score} x {C.RATE_PER_RISK_POINT}%)", risk_load)]
    cf_txt = ""
    if pd_pct is not None:
        comps.append((f"Cash-flow loading (simulated PD {pd_pct}%, free up to {C.CASHFLOW_PD_FREE_PCT}%)", cf_load))
        cf_txt = f" + cash-flow loading {cf_load}% (simulated default probability {pd_pct}%)"
    formula = (f"SIMULATED DEMO RATE = base {C.BASE_RATE_PCT}% + risk-score loading {risk_load}%{cf_txt} "
               f"= {rate}% p.a. (plus {C.PROCESSING_FEE_PCT}% processing fee). Not a real NBFC market rate.")
    if decision == "REJECT":
        return RateRecommendation(False, None, rate, "No rate offered because the invoice is REJECTED. Indicative only: " + formula, comps)
    if decision == "REVIEW":
        return RateRecommendation(True, rate, rate, "PROVISIONAL (subject to human review). " + formula, comps)
    return RateRecommendation(True, rate, rate, formula, comps)
