"""Pure normalization helpers. No raw identifying values are logged."""
import hashlib
import hmac
import json
import math
import re
from datetime import date, datetime
from pathlib import Path

HERE = Path(__file__).parent
# The catalog is schema metadata (codes, units, ingredients), not patient records.
UNITS = json.loads((HERE / "unit_catalog.json").read_text(encoding="utf-8"))
DRUGS = json.loads((HERE / "drug_catalog.json").read_text(encoding="utf-8"))
DATE_PATTERN = re.compile(r"\d{4}-\d{2}-\d{2}(?:T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})?)?")
CODE = re.compile(r"[0-9]{1,20}(?:-[0-9]{1,5})?")
# These conversions are explicit and code-specific: no guessing from unit strings.
CONVERSIONS = {
    ("10834-0", "g/dL"): 10.0,  # 1 g/dL = 10 g/L
    ("6768-6", "[iU]/L"): 1.0,
    ("1742-6", "[iU]/L"): 1.0,
    ("1920-8", "[iU]/L"): 1.0,
}

class BadRow(ValueError):
    """Only predefined reason codes are exposed to the audit ledger."""

def token(key, namespace, value):
    """HMAC prevents public dictionary attacks on predictable ID numbers.
    Domain separation avoids linking a name token to an unrelated ID token.
    128-bit truncated HMAC makes collision probability negligible for this dataset.
    """
    if not value:
        return ""
    msg = (namespace + "\x00" + str(value)).encode("utf-8")
    return hmac.new(key, msg, hashlib.sha256).hexdigest()[:32]

def event_token(key, table, fields):
    """Hash normalized non-identifying fields to recognize repeated records."""
    return token(key, table, json.dumps(fields, separators=(",", ":"), ensure_ascii=True))

def day(value, optional=False):
    """Validate the complete date/time, then keep the written calendar date.
    Do NOT convert to UTC: an offset can move a lab onto the wrong day.
    """
    if not value and optional:
        return ""
    if not value:
        raise BadRow("missing_required_date")
    try:
        if not DATE_PATTERN.fullmatch(value):
            raise ValueError
        if len(value) == 10:
            date.fromisoformat(value)
        else:
            if re.search(r"[+-][0-9]{2}:[6-9][0-9]$", value):
                raise ValueError
            datetime.fromisoformat(value.replace("Z", "+00:00"))
        return date.fromisoformat(value[:10]).isoformat()
    except ValueError:
        raise BadRow("invalid_date") from None

def age_on(birth, visit):
    """Age at a specific day, not current age or simply year subtraction."""
    b, v = date.fromisoformat(birth), date.fromisoformat(visit)
    return v.year - b.year - ((v.month, v.day) < (b.month, b.day))

def code(value):
    if not CODE.fullmatch(value):
        raise BadRow("invalid_or_missing_code")
    return value

def numeric(value):
    """Reject blanks, NaN, infinity and malformed numbers; keep zero."""
    if not value:
        raise BadRow("missing_value")
    try:
        if "_" in value:
            raise ValueError
        n = float(value)
    except ValueError:
        raise BadRow("invalid_numeric_value") from None
    if not math.isfinite(n):
        raise BadRow("invalid_numeric_value")
    return n

def lab_value(key, lab_code, typ, raw, unit, units=UNITS):
    """Return numeric value or opaque text token, canonical unit, conversion flag.
    The same LOINC code always stores one canonical unit; unknown codes fail closed.
    """
    spec = units.get(lab_code)
    if not spec:
        raise BadRow("unknown_lab_code")
    if typ != spec["type"]:
        raise BadRow("wrong_observation_type")
    if not raw:
        raise BadRow("missing_value")
    canonical = spec["unit"]
    if typ == "text":
        # Categorical results can contain free text. Retain equality, not content.
        if unit != canonical:
            raise BadRow("wrong_lab_unit")
        return None, token(key, "observation_text", raw), canonical, False
    if unit == canonical:
        return numeric(raw), "", canonical, False
    if (lab_code, unit) in CONVERSIONS and canonical == UNITS[lab_code]["unit"]:
        result = numeric(raw) * CONVERSIONS[(lab_code, unit)]
        if not math.isfinite(result):
            raise BadRow("invalid_numeric_value")
        return result, "", canonical, True
    raise BadRow("wrong_lab_unit")

def ingredients(rxnorm, description, drugs=DRUGS):
    """A curated code-to-ingredient map is safer than scraping free-text names.
    Recognize alternative metformin formulations via its whole ingredient word.
    Unknown codes otherwise require an explicit trusted catalog update.
    """
    if rxnorm in drugs:
        return drugs[rxnorm].split(" / ")
    if re.search(r"\bmetformin\b", description, re.I):
        # The research criterion is ingredient membership, not brand/dose.
        # Other unreviewed ingredients are not inferred from arbitrary text.
        return ["metformin"]
    raise BadRow("unknown_drug_code")

def clean(value):
    """Whitespace is not meaningful for CSV identifiers or clinical codes."""
    return (value or "").strip()
