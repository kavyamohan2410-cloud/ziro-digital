"""GSTIN validation.

Two DIFFERENT questions are answered separately:
  1. "GSTIN format valid"            -> pure maths/regex, no data needed.
  2. "Mock GST compliance record"    -> lookup in data/gst_records.json (FAKE data).

We do NOT connect to the real GST portal.
"""
import json
import re
from functools import lru_cache
from typing import Optional

from .config import DATA_DIR
from .models import GstinCheck

CHARSET = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
GSTIN_REGEX = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")
VALID_STATE_CODES = set(range(1, 39)) | {97, 99}
PAN_ENTITY_LETTERS = set("ABCFGHJLPT")   # 4th letter of PAN


def compute_checksum_char(first14: str) -> str:
    """Official GSTIN check-digit algorithm (mod 36)."""
    total = 0
    for i, ch in enumerate(first14):
        value = CHARSET.index(ch) * (1 if i % 2 == 0 else 2)
        total += value // 36 + value % 36
    return CHARSET[(36 - total % 36) % 36]


def validate_gstin_format(gstin: Optional[str]):
    """Return (is_valid, reason)."""
    if not gstin:
        return False, "GSTIN is missing"
    g = gstin.strip().upper()
    if len(g) != 15:
        return False, f"Length is {len(g)}, must be 15"
    if not GSTIN_REGEX.match(g):
        return False, "Pattern wrong (expected 2 digits + 5 letters + 4 digits + letter + entity + 'Z' + checksum)"
    if int(g[:2]) not in VALID_STATE_CODES:
        return False, f"State code {g[:2]} is not a valid Indian state/UT code"
    if g[5] not in PAN_ENTITY_LETTERS:
        return False, f"PAN entity letter '{g[5]}' is not a recognised type"
    if compute_checksum_char(g[:14]) != g[14]:
        return False, "Checksum character does not match (likely a typo or tampered number)"
    return True, "Structure, state code and checksum are all valid"


@lru_cache(maxsize=1)
def _load_records() -> dict:
    with open(DATA_DIR / "gst_records.json", encoding="utf-8") as f:
        return json.load(f)["records"]


def check_gstin(gstin: Optional[str]) -> GstinCheck:
    ok, reason = validate_gstin_format(gstin)
    g = gstin.strip().upper() if gstin else None
    if not ok:
        return GstinCheck(g, False, reason, False, "INVALID_FORMAT",
                          note="Mock lookup skipped because the format is invalid.")
    rec = _load_records().get(g)
    if rec is None:
        return GstinCheck(g, True, reason, False, "NOT_FOUND",
                          note="Format is valid but NO mock compliance record exists. Cannot assume it is safe.")
    return GstinCheck(g, True, reason, True, rec["status"], rec.get("legal_name"),
                      rec.get("returns_filed_on_time_last_6"), rec.get("note", ""))
