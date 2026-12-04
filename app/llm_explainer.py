"""OPTIONAL LLM step. Used ONLY to write a plain-English summary of a decision that
the deterministic rules already made. The LLM never sees a choice to make: it cannot
change the score, flags or decision. Disabled unless ANTHROPIC_API_KEY is set."""
import os
from typing import Optional


def llm_available() -> bool:
    return bool(os.getenv("ANTHROPIC_API_KEY"))


def explain(result) -> Optional[str]:
    if not llm_available() or not result.decision:
        return None
    try:
        import anthropic
        facts = (f"Decision: {result.decision.decision}. Risk score: {result.risk.score}/100.\n"
                 f"Duplicate status: {result.duplicate.status}.\n"
                 "Flags: " + "; ".join(f"{f.code}: {f.message}" for f in result.risk.flags) + "\n"
                 "Score breakdown: " + "; ".join(f"{i.name} {i.points:g}/{i.max_points}" for i in result.risk.items))
        client = anthropic.Anthropic()
        msg = client.messages.create(
            model=os.getenv("LLM_MODEL", "claude-haiku-5-5"), max_tokens=400,
            system=("You explain an NBFC invoice-discounting decision to a credit underwriter in 4-6 plain sentences. "
                    "Use ONLY the facts given. Do not invent numbers. Do not change or second-guess the decision. "
                    "Mention that data is mock/demo."),
            messages=[{"role": "user", "content": facts}])
        return msg.content[0].text
    except Exception as e:   # never let the LLM break underwriting
        return f"(LLM summary unavailable: {type(e).__name__})"
