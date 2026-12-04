"""Runs every sample invoice through the agent and prints a summary table."""
import json, sys
from datetime import date
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from app.agent import run_underwriting

for c in json.loads((ROOT / "data/test_cases.json").read_text()):
    r = run_underwriting((ROOT / "sample_invoices" / c["file"]).read_bytes(), c["file"], c["buyer_gstin"], as_of=date(2026, 12, 3))
    score = r.risk.score if r.risk else "-"
    dup = r.duplicate.status if r.duplicate else "-"
    ok = "OK " if r.decision.decision == c["expected"] else "BAD"
    print(f"{ok} {c['name']:<42} expected={c['expected']:<7} got={r.decision.decision:<7} score={score:<4} dup={dup}")
    if "-v" in sys.argv:
        print("   flags:", [f.code for f in (r.risk.flags if r.risk else [])], "| missing:", r.extraction.missing_fields, r.extraction.warnings)
