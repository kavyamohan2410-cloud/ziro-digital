"""Streamlit UI.  Run:  streamlit run streamlit_app.py"""
import json
from datetime import date

import pandas as pd
import streamlit as st

from app import config as C
from app.agent import run_underwriting
from app.llm_explainer import llm_available
from app.report_generator import SAFE_FAIL_MSG

st.set_page_config(page_title="Invoice Discounting Risk Agent", page_icon="🧾", layout="wide")
st.markdown("""<style>
.block-container{padding-top:1.5rem;max-width:1200px}
.decision{padding:18px 22px;border-radius:12px;font-size:1.6rem;font-weight:700;text-align:center;color:#fff}
.APPROVE{background:#1b8a5a}.REVIEW{background:#d98a00}.REJECT{background:#c0392b}
.small{color:#6b7280;font-size:.85rem}
</style>""", unsafe_allow_html=True)

st.title("🧾 NBFC Invoice Discounting — Risk Assessment Agent")
st.warning("**DEMO / SIMULATION.** GST records, funded-invoice database, repayment history, cash-flow data and rates are "
           "all **mock data**. This is not the real GST portal and not a real credit approval.")

samples = json.loads((C.DATA_DIR / "test_cases.json").read_text())

with st.sidebar:
    st.header("1 · Invoice")
    mode = st.radio("Source", ["Sample test case", "Upload my own"])
    file_bytes, fname, default_gstin = None, None, ""
    if mode == "Sample test case":
        pick = st.selectbox("Test case", samples, format_func=lambda c: c["name"])
        p = C.SAMPLE_DIR / pick["file"]
        file_bytes, fname, default_gstin = p.read_bytes(), pick["file"], pick["buyer_gstin"]
        st.caption(f"Expected outcome: **{pick['expected']}**")
    else:
        up = st.file_uploader("Invoice PDF or .txt", type=["pdf", "txt"])
        if up:
            file_bytes, fname = up.read(), up.name
    st.header("2 · Buyer / debtor GSTIN")
    buyer_gstin = st.text_input("Buyer GSTIN (entered by underwriter)", value=default_gstin,
                                key=f"g_{fname}").strip().upper()
    st.header("3 · Vendor repayment history")
    hist_up = st.file_uploader("Optional JSON override", type=["json"],
                               help='Format: {"history":[{"invoice_no","amount","due_date","paid_date","status"}]}')
    st.caption("If none uploaded, the mock repayment database is looked up by seller GSTIN.")
    use_llm = st.checkbox("Add LLM plain-English summary", value=False, disabled=not llm_available(),
                          help="Needs ANTHROPIC_API_KEY. The LLM only explains; it never decides.")
    run = st.button("▶ Run Underwriting", type="primary", width="stretch", disabled=file_bytes is None)

if run:
    override = json.loads(hist_up.read()) if hist_up else None
    st.session_state["res"] = run_underwriting(file_bytes, fname, buyer_gstin, override, date.today(), use_llm)

res = st.session_state.get("res")
if not res:
    st.info("Pick a sample test case in the sidebar and click **Run Underwriting**.")
    st.stop()

ex, inv, dec = res.extraction, res.extraction.invoice, res.decision

# ---- headline ---------------------------------------------------------------
c1, c2, c3, c4 = st.columns([2, 1, 1, 1])
c1.markdown(f'<div class="decision {dec.decision}">{dec.decision}</div>', unsafe_allow_html=True)
c2.metric("Risk score", f"{res.risk.score} / 100" if res.risk else "n/a")
c3.metric("Duplicate status", res.duplicate.status.title() if res.duplicate else "n/a")
c4.metric("Rate (simulated)", f"{res.rate.rate_pct}% p.a." if res.rate and res.rate.rate_pct else "—")

if not ex.complete:
    st.error(f"**{SAFE_FAIL_MSG}**")
    st.write("Missing fields:", ", ".join(ex.missing_fields))
    for w in ex.warnings:
        st.caption(f"⚠ {w}")
else:
    st.write(dec.explanation)

tabs = st.tabs(["Invoice", "GST validation", "Duplicate check", "Risk score & flags",
                "Rate", "Cash-flow (extra)", "Term sheet (extra)", "Audit report"])

with tabs[0]:
    st.caption(f"Extraction: **{ex.method}**, confidence **{ex.confidence}**")
    d = {k: v for k, v in inv.__dict__.items() if k not in ("line_items", "other_details")}
    st.table(pd.DataFrame({"Field": list(d), "Value": [str(v) if v is not None else "❌ MISSING" for v in d.values()]}))
    if inv.line_items:
        st.subheader("Line items")
        st.dataframe(pd.DataFrame([li.__dict__ for li in inv.line_items]), width="stretch")
    if inv.other_details:
        st.subheader("Other details"); st.json(inv.other_details)
    for w in ex.warnings:
        st.caption(f"⚠ {w}")

with tabs[1]:
    if res.seller_gst:
        rows = []
        for label, c in [("Seller (invoice)", res.seller_gst), ("Buyer (invoice)", res.buyer_gst),
                         ("Buyer (entered)", res.entered_buyer_gst)]:
            if c:
                rows.append({"Party": label, "GSTIN": c.gstin,
                             "Format valid": "✅ YES" if c.format_valid else "❌ NO",
                             "Mock record found": "✅ YES" if c.record_found else "❌ NO",
                             "Mock status": c.status, "Registered name (mock)": c.registered_name or "-"})
        st.dataframe(pd.DataFrame(rows), width="stretch")
        st.caption("“Format valid” = structure + checksum maths. “Mock record found” = our fake local database. Two different questions.")
    else:
        st.info("Skipped: invoice incomplete.")

with tabs[2]:
    if res.duplicate:
        st.subheader(res.duplicate.status)
        st.write(res.duplicate.explanation)
        st.dataframe(pd.DataFrame([{"Check": c.check, "Match": "🔴 YES" if c.matched else "—", "Detail": c.detail}
                                   for c in res.duplicate.checks]), width="stretch")
        if res.duplicate.matched_records:
            st.write("Matched funded records:"); st.dataframe(pd.DataFrame(res.duplicate.matched_records))
    else:
        st.info("Skipped: invoice incomplete.")

with tabs[3]:
    if res.risk:
        cats = pd.DataFrame({"Category": list(C.MAX_POINTS), "Points": [res.risk.category_totals.get(k, 0) for k in C.MAX_POINTS],
                             "Max": list(C.MAX_POINTS.values())})
        st.bar_chart(cats.set_index("Category")[["Points", "Max"]])
        st.dataframe(pd.DataFrame([{"Category": i.category, "Item": i.name, "Points": i.points, "Max": i.max_points, "Why": i.reason}
                                   for i in res.risk.items]), width="stretch")
        st.subheader("Risk flags")
        icon = {"CRITICAL": "🔴", "WARNING": "🟠", "INFO": "🔵"}
        for f in res.risk.flags:
            st.markdown(f"{icon[f.severity]} **{f.code}** — {f.message}" + (f" *(forces {f.forces})*" if f.forces else ""))
        if not res.risk.flags:
            st.success("No risk flags.")
        st.subheader("Decision rules that fired")
        for r_ in dec.rules_fired:
            st.write("•", r_)
    else:
        st.info("No score: invoice could not be verified.")

with tabs[4]:
    st.write(res.rate.explanation)
    if res.rate.applicable:
        st.metric("Simulated annual rate", f"{res.rate.rate_pct}%")
    if res.rate.components:
        st.write("Rate build-up (% p.a.):")
        st.table(pd.DataFrame(res.rate.components, columns=["Component", "% p.a."]))

with tabs[5]:
    cf = res.cashflow
    if cf:
        st.warning(cf["label"])
        st.metric("Simulated 6-month probability of default", f"{cf['probability_of_default_pct']}%")
        st.json(cf["metrics"]); st.write("How it was built (percentage points):")
        st.table(pd.DataFrame(cf["components"], columns=["Component", "Points"]))
    else:
        st.info("No simulated bank ledger for this vendor.")

with tabs[6]:
    if res.term_sheet:
        st.markdown(res.term_sheet)
        c1, c2 = st.columns(2)
        c1.download_button("⬇ Download term sheet letter (PDF)", res.term_sheet_pdf, "term_sheet.pdf",
                           mime="application/pdf")
        c2.download_button("⬇ Download as Markdown", res.term_sheet, "term_sheet.md")
    else:
        st.info("Term sheets are generated only for APPROVE decisions.")

with tabs[7]:
    st.download_button("⬇ Download audit report (.md)", res.report_markdown, "underwriting_audit_report.md")
    st.markdown(res.report_markdown)
