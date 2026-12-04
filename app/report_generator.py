"""Builds the underwriting audit report (Markdown) from the agent's results.
Deterministic template: every number comes straight from the earlier steps."""

SAFE_FAIL_MSG = "Unable to verify invoice because required fields are missing. Manual review required."


def _gst_block(label, c):
    if c is None:
        return f"{label} GSTIN: not available\n"
    return (f"**{label} GSTIN:** `{c.gstin}`\n"
            f"- GSTIN format valid: **{'YES' if c.format_valid else 'NO'}** - {c.format_reason}\n"
            f"- Mock GST compliance record found: **{'YES' if c.record_found else 'NO'}** (status: {c.status}"
            f"{', registered name: ' + c.registered_name if c.registered_name else ''})\n"
            f"- Note: {c.note or '-'}\n")


def build_report(r) -> str:
    ex, inv = r.extraction, r.extraction.invoice
    L = ["# Underwriting Risk Audit Report",
         "> DEMO / SIMULATION: GST records, funded-invoice data, repayment history and rates are MOCK data. "
         "Not a real GST-portal lookup and not a real credit approval.\n"]

    if not ex.complete:
        L += ["## Credit Decision", "**REVIEW** (safe failure - nothing was guessed)\n",
              f"**{SAFE_FAIL_MSG}**\n",
              f"Missing / unreadable fields: {', '.join(ex.missing_fields)}\n",
              "No risk score or rate was calculated because the inputs cannot be trusted.\n",
              f"Extraction method: {ex.method}; warnings: {'; '.join(ex.warnings) or '-'}\n",
              "## Audit Trail"] + [f"{i + 1}. {s}" for i, s in enumerate(r.audit_trail)]
        return "\n".join(L)

    L += ["## Invoice Summary",
          f"- Invoice number: {inv.invoice_number}", f"- Invoice date: {inv.invoice_date}",
          f"- Seller: {inv.seller_name}", f"- Seller GSTIN: {inv.seller_gstin}",
          f"- Buyer: {inv.buyer_name}", f"- Buyer GSTIN: {inv.buyer_gstin}",
          f"- Invoice amount: {inv.currency} {inv.total_amount:,.2f} (subtotal {inv.subtotal}, GST {inv.tax_amount})",
          f"- Due date: {inv.due_date}",
          f"- Extraction: {ex.method}, confidence {ex.confidence}", ""]
    if inv.line_items:
        L += ["| # | Description | HSN | Qty | Unit price | Amount |", "|---|---|---|---|---|---|"]
        L += [f"| {i + 1} | {li.description} | {li.hsn} | {li.quantity:g} | {li.unit_price:,.2f} | {li.amount:,.2f} |"
              for i, li in enumerate(inv.line_items)]
        L.append("")

    L += ["## GST Validation", _gst_block("Seller", r.seller_gst), _gst_block("Buyer (on invoice)", r.buyer_gst)]
    if r.entered_buyer_gst:
        L.append(_gst_block("Buyer (entered by underwriter)", r.entered_buyer_gst))

    d = r.duplicate
    L += ["## Duplicate Check"] + [f"- {'MATCH' if c.matched else 'no match'} | {c.check}: {c.detail}" for c in d.checks]
    L += [f"\n**Final duplicate status: {d.status}** - {d.explanation}\n"]

    p = r.repayment
    L += ["## Repayment Risk",
          f"- History source: {p.source}; records: {p.total_invoices}",
          f"- Paid on time: {p.on_time}; late payments: {p.late}; defaults: {p.defaults}; average days late: {p.avg_days_late}"
          if p.history_found else "- No repayment history found", ""]

    L += ["## Risk Flags"] + [f"- [{f.severity}] {f.code}: {f.message}" + (f"  -> forces {f.forces}" if f.forces else "")
                              for f in r.risk.flags] + [""]
    L += ["## Risk Score", f"**{r.risk.score} / 100** (0 = very low risk, 100 = very high risk)\n",
          "| Category | Points | Max |", "|---|---|---|"]
    from .config import MAX_POINTS
    L += [f"| {k} | {r.risk.category_totals.get(k, 0):g} | {v} |" for k, v in MAX_POINTS.items()]
    L += ["", "Where the points came from:"] + [f"- {i.name}: {i.points:g}/{i.max_points} - {i.reason}" for i in r.risk.items] + [""]
    L += ["## Credit Decision", f"**{r.decision.decision}**\n"]
    L += ["## Recommended Discounting Rate",
          (f"**{r.rate.rate_pct}% p.a. (simulated)**" if r.rate.applicable else "**Not offered (rejected)**"),
          r.rate.explanation, ""]
    L += ["## Reasoning", r.decision.explanation, "", "Rules that fired:"] + [f"- {x}" for x in r.decision.rules_fired] + [""]
    if r.cashflow:
        cf = r.cashflow
        L += ["## Cash-flow Default Probability (extra credit)",
              f"*{cf['label']}*", f"- Simulated probability of default: **{cf['probability_of_default_pct']}%** (informational only; not part of the score)"]
        L += [f"- {n}: +{v}%" for n, v in cf["components"]] + [""]
    if r.llm_summary:
        L += ["## AI-written plain-language summary (LLM)", r.llm_summary,
              "*The LLM only explains - it cannot change the score or decision.*", ""]
    L += ["## Audit Trail"] + [f"{i + 1}. {s}" for i, s in enumerate(r.audit_trail)]
    return "\n".join(L)
