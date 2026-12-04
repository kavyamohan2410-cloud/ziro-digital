# NBFC Invoice Discounting — Risk Assessment Agent (DEMO)

An AI-agent-style underwriting assistant. A credit underwriter uploads an invoice PDF, enters the buyer's GSTIN, and the
agent returns a **risk score (0–100)**, **duplicate status**, **explicit risk flags**, a **recommended (simulated) discounting
rate**, an **APPROVE / REVIEW / REJECT** decision, and a full **audit report**.

> ⚠️ **Everything is mock/simulated.** GST records, funded invoices, repayment history, bank ledgers and rates are invented.
> We do **not** connect to the real GST portal. This is not a real credit approval system.

## 1. Run it (5 minutes)

```bash
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python scripts/generate_mock_data.py                    # (already generated; re-run any time)
streamlit run streamlit_app.py                          # the UI
python -m pytest -q                                     # 19 tests
python scripts/run_all_cases.py                         # all 7 test cases in the terminal
uvicorn app.main:app --reload                           # optional REST API at /docs
```
OCR needs the Tesseract and Poppler programs installed (`sudo apt install tesseract-ocr poppler-utils`,
`brew install tesseract poppler`, or on Windows install both and add to PATH). Without them everything works except scanned PDFs.

## 2. How the agent works (the flow)

```
Upload invoice ─► read text (pdfplumber → pypdf → OCR) ─► extract fields (regex)
   │ any required field missing?  ──YES──► SAFE FAILURE: REVIEW, no guessing, stop
   ▼
validate GSTIN format (checksum) ─► MOCK GST compliance lookup ─► duplicate check (SQLite)
   ▼
repayment history summary ─► weighted risk score ─► flags ─► decision + simulated rate
   ▼
(extra) simulated cash-flow default probability · term sheet if APPROVE
   ▼
audit report (+ optional LLM plain-English summary)   — every step is written to an audit trail
```

| File | Job |
|---|---|
| `app/invoice_parser.py` | read PDF/text/OCR, extract fields |
| `app/gst_validator.py` | format + checksum validation, mock compliance lookup |
| `app/duplicate_checker.py` | SQLite duplicate / similarity checks |
| `app/repayment.py` | counts late payments / defaults from history |
| `app/risk_engine.py` | the points model + flags |
| `app/decision_engine.py` | decision rules + rate formula |
| `app/cashflow.py`, `app/term_sheet.py` | extra credit |
| `app/report_generator.py` | audit report |
| `app/llm_explainer.py` | optional LLM summary |
| `app/agent.py` | runs the steps in order, keeps audit trail |
| `app/config.py` | **every weight/threshold in one place** |

**Why each library:** `pdfplumber` – accurate text + table layout from digital PDFs · `pypdf` – lightweight fallback ·
`pdf2image` + `pytesseract` (Tesseract) – OCR for scanned PDFs only · `sqlite3` – duplicate database · `reportlab` – makes the sample PDFs ·
`streamlit` – UI · `fastapi` – optional API.

## 3. Risk score — the formula (max 100)

`Score = GST (30) + Duplicate (25) + Repayment (25) + Invoice anomaly (10) + Info mismatch (10)`

| Category | How points are given |
|---|---|
| **GST** (15 per party) | invalid format 15 · cancelled 15 · suspended 12 · high-risk 10 · no mock record 7 · active 0 · (+3 if active but ≤3/6 returns filed on time) |
| **Duplicate** | no duplicate 0 · possible 12 · confirmed 25 |
| **Repayment** | late-payment rate ×16 (max 8) + avg days late ÷7.5 (max 4) + 7 per default (max 13). No/thin history = 10 |
| **Anomaly** | amount >3× vendor average 5, >5× 8 · subtotal+GST≠total 5 · items≠subtotal 5 · term >90 days 3 · due before invoice date 5 (max 10) |
| **Mismatch** | buyer GSTIN on invoice ≠ entered 6 · name ≠ mock registered name 4 each · seller = buyer 10 (max 10) |

## 4. Decision rules ("flags beat the number")

1. Score band: **0–30 APPROVE**, **31–60 REVIEW**, **61–100 REJECT**.
2. Flags can only push the decision **up**, never down:
   * **→ REJECT**: confirmed duplicate · GSTIN cancelled · 2+ past defaults · seller = buyer
   * **→ at least REVIEW**: possible duplicate · invalid GSTIN · GSTIN not in mock records · suspended/high-risk GSTIN · buyer GSTIN mismatch ·
     name mismatch · arithmetic mismatch · no repayment history · any default · >25% late · amount >3× normal or above ₹10,00,000 · OCR-read invoice · low extraction confidence
3. Missing required fields → **safe failure**: REVIEW, no score, no rate, nothing guessed.

This is why the "Duplicate" sample has a score of only 27 (APPROVE band) yet is **REJECTED**.

## 5. Discounting rate (simulated)

`rate = 11.0% base + 0.10% × risk score + cash-flow loading` → score 0 = 11%, 30 = 14%, 60 = 17% before the loading. The cash-flow loading is `0.05% × (simulated PD% − 5)` (zero at or below 5%, capped at 3%; none if the vendor has no mock bank ledger). +1% processing fee. REVIEW = provisional, REJECT = no rate (indicative only).

## 5b. Extra credit
* **Cash-flow default probability** (`app/cashflow.py`): from 6 months of simulated bank-ledger data (credits, debits, balances, negative-balance days) plus repayment history. It never changes the risk score or decision, but it now adds a small loading to the discounting rate.
* **Term sheet letter** (`app/term_sheet.py`): for APPROVE only. A formal letter (reference, date, addressee, subject, terms, rate build-up, conditions, acceptance block), downloadable as PDF or Markdown. The lender name is fictional.

## 6. Where the LLM is (and isn't) used

* **Not** used for extraction, GST checks, duplicates, scoring, decision or rate – those are deterministic Python so results are reproducible and auditable.
* **Optionally** used (set `ANTHROPIC_API_KEY`, tick the box in the UI) to rewrite the already-computed result as a plain-English summary.
  It receives only the computed facts and cannot change the decision. The app works fully without it.
* Possible future LLM use: extracting fields from messy invoice layouts (output would still be validated by the same checks).

## 7. Test cases (`sample_invoices/`)

| # | File | Expected | Why |
|---|---|---|---|
| 1 | `safe_invoice.pdf` | APPROVE | valid active GSTINs, clean history, new amount → term sheet generated |
| 2 | `duplicate_invoice.pdf` | REJECT | same number+seller+amount already funded |
| 3 | `gst_mismatch_invoice.pdf` | REVIEW | buyer GSTIN has wrong checksum and differs from entered GSTIN |
| 4 | `poor_repayment_invoice.pdf` | REJECT | vendor has 2 defaults and 50% late payments |
| 5 | `incomplete_invoice.pdf` | REVIEW | no buyer GSTIN / due date / total → "Unable to verify… Manual review required." |
| 6 | `corrupted_invoice.pdf` | REVIEW | unreadable file → safe failure |
| 7 | `scanned_safe_invoice.pdf` | REVIEW | image-only PDF → OCR path; OCR-read invoices are never auto-approved |

## 8. Deploy for a live demo (free)
Push to GitHub → [share.streamlit.io](https://share.streamlit.io) → New app → pick the repo and `streamlit_app.py`.
`packages.txt` installs Tesseract/Poppler automatically. Add `ANTHROPIC_API_KEY` under *Secrets* only if you want the LLM summary.

<<<<<<< HEAD
## 9. Limitations (say these in the interview)
=======
## 9. Limitations 
>>>>>>> origin/main
Regex extraction only handles this invoice layout; mock data only; rate/limits are illustrative; the cash-flow probability is a hand-written
simulation, not a trained model; duplicate DB is reloaded from JSON on each run.
