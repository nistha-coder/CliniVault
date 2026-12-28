"""Count-only query interface.

Parameterized statements do not accept SQL fragments or patient-level filters.
Only a fixed whitelist of comparison operators enters the SQL string.
"""
from contextlib import closing
import math
import re
import sqlite3
from pathlib import Path

MIN_COHORT = 10  # Assignment's minimum disclosure threshold, including zero.
RESEARCH_QUERY = {
    "diagnosis": "44054006", "drug": "metformin", "min_age": 18,
    "lab_code": "4548-4", "operator": ">", "value": 5.7, "after_first_drug": True,
}
ALLOWED = frozenset(RESEARCH_QUERY) | {"rxnorm"}
OPS = {"=", ">", ">=", "<", "<="}

class QueryError(ValueError):
    """Safe validation errors never repeat user-supplied input."""

def connect(db_path):
    # SQLite read-only URI prevents accidental modifications by the API.
    p = Path(db_path).resolve()
    if not p.is_file():
        raise QueryError("Database not found; run build first.")
    con = sqlite3.connect(p.as_uri() + "?mode=ro", uri=True)
    con.execute("PRAGMA query_only=ON")
    return con

def validate(q):
    if not isinstance(q, dict) or set(q) - ALLOWED:
        raise QueryError("Unsupported query fields; patient-level filters and SQL are forbidden.")
    q = {k:v for k,v in q.items() if v is not None and v != ""}
    if not any(k in q for k in ("diagnosis","drug","rxnorm","lab_code")):
        raise QueryError("Specify at least one clinical criterion.")
    for field, pattern in (("diagnosis",r"[0-9]{1,20}"),("rxnorm",r"[0-9]{1,20}"),
                           ("lab_code",r"[A-Z0-9][A-Z0-9._-]{0,29}")):
        if field in q and (not isinstance(q[field],str) or not re.fullmatch(pattern,q[field])):
            raise QueryError("Clinical codes must be in the expected numeric format.")
    if "drug" in q:
        if not isinstance(q["drug"],str) or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9 -]{0,79}",q["drug"]):
            raise QueryError("Drug must be a generic ingredient name.")
        q["drug"] = q["drug"].lower().strip()
    if "drug" in q and "rxnorm" in q:
        raise QueryError("Choose a generic drug OR an RxNorm code.")
    has_drug = "drug" in q or "rxnorm" in q
    if "min_age" in q and (type(q["min_age"]) is not int or not 0 <= q["min_age"] <= 125 or not has_drug):
        raise QueryError("Age must be an integer 0–125 and requires a drug criterion.")
    if "after_first_drug" in q and type(q["after_first_drug"]) is not bool:
        raise QueryError("after_first_drug must be true or false.")
    if q.get("after_first_drug") and (not has_drug or "lab_code" not in q):
        raise QueryError("Temporal comparison requires a drug and a lab code.")
    if "operator" in q or "value" in q:
        if "lab_code" not in q or not isinstance(q.get("operator"),str) or q["operator"] not in OPS:
            raise QueryError("A numeric comparison needs a lab code and an allowed operator.")
        v=q.get("value")
        if type(v) not in (int,float) or abs(v)>1e12 or not math.isfinite(v):
            raise QueryError("A finite numeric threshold is required.")
    return q

def statement(q, *, stored_age=True):
    """A first-drug CTE prevents a later prescription from changing age or chronology.
    EXISTS tests prevent join multiplication when a patient has repeated diagnoses/labs.
    """
    q = validate(q)
    args, terms = [], []
    cte, join = "", ""
    if "drug" in q or "rxnorm" in q:
        if "drug" in q:
            cte="WITH first_drug AS (SELECT patient_id, MIN(start_date) first_date FROM drug_ingredients WHERE ingredient=? GROUP BY patient_id)"
            args.append(q["drug"])
        else:
            cte="WITH first_drug AS (SELECT patient_id, MIN(start_date) first_date FROM medications WHERE rxnorm=? GROUP BY patient_id)"
            args.append(q["rxnorm"])
        join="JOIN first_drug d ON d.patient_id=p.patient_id"
    if "min_age" in q:
        if stored_age:
            # Match the selected ingredient or product on the earliest day.
            # All medications on that patient-day have the same original age.
            terms.append("EXISTS (SELECT 1 FROM medications m WHERE m.patient_id=p.patient_id AND m.start_date=d.first_date AND m.age_at_start>=?)")
        else:
            # Legacy databases always stored unshifted dates.
            terms.append("(CAST(substr(d.first_date,1,4) AS INTEGER)-CAST(substr(p.birth_date,1,4) AS INTEGER)-(substr(d.first_date,6,5)<substr(p.birth_date,6,5))) >= ?")
        args.append(q["min_age"])
    if "diagnosis" in q:
        terms.append("EXISTS (SELECT 1 FROM conditions c WHERE c.code=? AND c.patient_id=p.patient_id)")
        args.append(q["diagnosis"])
    if "lab_code" in q:
        lab="EXISTS (SELECT 1 FROM observations o WHERE o.patient_id=p.patient_id AND o.code=?"
        args.append(q["lab_code"])
        if "operator" in q:
            lab += " AND o.numeric_value IS NOT NULL AND o.numeric_value " + q["operator"] + " ?"
            args.append(q["value"])
        if q.get("after_first_drug"):
            lab += " AND o.test_date > d.first_date"  # same calendar day never qualifies
        terms.append(lab+")")
    sql=f"{cte} SELECT COUNT(*) FROM patients p {join}"
    if terms:
        sql+=" WHERE "+" AND ".join(terms)
    return sql, args

def suppress(count):
    """Do not expose the true small count, even when it is zero."""
    return {"status":"ok","count":count,"minimum_cohort":MIN_COHORT} if count>=MIN_COHORT else {
        "status":"suppressed","message":"Count below the minimum cohort size; result withheld.",
        "minimum_cohort":MIN_COHORT}

def count(db_path, q):
    """Only publicly callable result; no patient IDs nor group membership."""
    with closing(connect(db_path)) as con:
        stored_age = any(col[1] == "age_at_start" for col in con.execute("PRAGMA table_info(medications)"))
        sql,args=statement(q, stored_age=stored_age)
        answer=con.execute(sql,args).fetchone()[0]
    return suppress(answer)
