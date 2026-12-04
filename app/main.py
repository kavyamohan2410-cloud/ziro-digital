"""Optional FastAPI wrapper:  uvicorn app.main:app --reload   ->  http://localhost:8000/docs"""
import json
from typing import Optional

from fastapi import FastAPI, File, Form, UploadFile

from .agent import run_underwriting

app = FastAPI(title="NBFC Invoice Discounting Risk Agent (DEMO - mock data)")


@app.get("/health")
def health():
    return {"status": "ok", "note": "Demo service: all GST/funded/repayment data is mock."}


@app.post("/underwrite")
async def underwrite(invoice: UploadFile = File(...), buyer_gstin: str = Form(""),
                     repayment_history_json: Optional[UploadFile] = File(None)):
    override = json.loads(await repayment_history_json.read()) if repayment_history_json else None
    res = run_underwriting(await invoice.read(), invoice.filename, buyer_gstin, override)
    return {"decision": res.decision.decision,
            "risk_score": res.risk.score if res.risk else None,
            "duplicate_status": res.duplicate.status if res.duplicate else None,
            "recommended_rate_pct": res.rate.rate_pct if res.rate else None,
            "flags": [f.__dict__ for f in res.risk.flags] if res.risk else [],
            "explanation": res.decision.explanation,
            "report_markdown": res.report_markdown}
