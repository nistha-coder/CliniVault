"""Reproducible, aggregate-only exploration of raw and normalized data.

Raw scan identifies exact duplicates separately from normalized duplicates.
No examples, row values, identifying details, or patient-level datasets are exported.
"""
import csv
import hashlib
from contextlib import closing
import json
from collections import Counter
from pathlib import Path
from .query import connect, count, RESEARCH_QUERY, MIN_COHORT
from .pipeline import FILES, PROFILE_FIELDS

def raw_profile(data_dir):
    """Stream each file. Keep only digest sets and aggregate counts in memory."""
    data_dir=Path(data_dir)
    report={}
    for table in FILES:
        seen=set()
        codes=set()
        excepted=Counter()
        blank=Counter()
        types=Counter()
        formats=Counter()
        cnt=0
        with (data_dir/f"{table}.csv").open(encoding="utf-8-sig",newline="") as f:
            reader = csv.reader(f, strict=True)
            header = next(reader)
            for values in reader:
                cnt+=1
                # Hashes are only used temporarily for exact row equality; never exported.
                d=hashlib.sha256(json.dumps(values,sort_keys=True,ensure_ascii=True).encode()).digest()
                if d in seen:
                    excepted["exact_duplicates"]+=1
                else:
                    seen.add(d)
                if len(values) != len(header):
                    excepted["malformed_rows"] += 1
                    continue
                row = dict(zip(header, values))
                blank.update(k for k,v in row.items() if k in PROFILE_FIELDS and not (v or "").strip())
                if (row.get("CODE") or "").strip():
                    codes.add(row["CODE"])
                if row.get("TYPE"):
                    types[row["TYPE"] if row["TYPE"] in ("text","numeric") else "other"]+=1
                for field in ("START","STOP","DATE","BIRTHDATE","DEATHDATE"):
                    if row.get(field):
                        formats["date_only" if len(row[field])==10 else "timestamp_or_other"]+=1
        report[table]={"rows":cnt,"malformed_rows":excepted["malformed_rows"],"exact_duplicates":excepted["exact_duplicates"],"blank_fields":dict(blank),
                       "distinct_codes":len(codes),"observation_types":dict(types),"nonblank_date_formats":dict(formats)}
    return report

def safe_groups(rows):
    """Do not display rare categories or counts of fewer than ten distinct patients."""
    return [{"label":label,"patients":n} for label,n in rows if n>=MIN_COHORT]

def normalized_profile(db):
    with closing(connect(db)) as con:
        quality=json.loads(con.execute("SELECT value FROM metadata WHERE key='quality'").fetchone()[0])
        # Top codes show unique patient coverage, not frequency inflated by repeat tests.
        diagnoses=safe_groups(con.execute("SELECT code, count(DISTINCT patient_id) n FROM conditions GROUP BY code HAVING n>=10 ORDER BY n DESC, code LIMIT 10"))
        drugs=safe_groups(con.execute("SELECT ingredient, count(DISTINCT patient_id) n FROM drug_ingredients GROUP BY ingredient HAVING n>=10 ORDER BY n DESC, ingredient LIMIT 10"))
        labs=safe_groups(con.execute("SELECT code, count(DISTINCT patient_id) n FROM observations GROUP BY code HAVING n>=10 ORDER BY n DESC, code LIMIT 10"))
        # One maximum HbA1c per person prevents repeat measurements dominating the distribution.
        # Mutually exclusive bins are broad, independent of date and demographic identifiers.
        bins=safe_groups(con.execute("""
        WITH per_patient AS (SELECT patient_id, MAX(numeric_value) AS val FROM observations
          WHERE code='4548-4' AND numeric_value IS NOT NULL GROUP BY patient_id),
        binned AS (SELECT CASE WHEN val<=5.7 THEN '≤ 5.7%'
          WHEN val<=6.5 THEN '>5.7–6.5%' WHEN val<=8 THEN '>6.5–8%'
          ELSE '>8%' END AS bin FROM per_patient)
        SELECT bin,COUNT(*) FROM binned GROUP BY bin ORDER BY MIN(CASE bin WHEN '≤ 5.7%' THEN 1 WHEN '>5.7–6.5%' THEN 2 WHEN '>6.5–8%' THEN 3 ELSE 4 END)
        """))
        # Quantify table coverage by distinct patients with at least one accepted record.
        coverage=safe_groups([(t,con.execute("SELECT COUNT(DISTINCT patient_id) FROM "+t).fetchone()[0]) for t in FILES])
        audit=[{"source":s,"action":a,"reason":r,"rows":c} for s,a,r,c in con.execute(
            "SELECT source,action,reason,COUNT(*) FROM audit_log GROUP BY source,action,reason ORDER BY source,reason")]
    # Each stage is count-only and individually suppressed; do not disclose complementary sets.
    stages=[]
    for label,q in [
        ("Metformin users",{"drug":"metformin"}),
        ("Adults at first metformin",{"drug":"metformin","min_age":18}),
        ("Adults with diabetes",{"drug":"metformin","min_age":18,"diagnosis":"44054006"}),
        ("Research cohort",RESEARCH_QUERY)]:
        stages.append({"label":label,**count(db,q)})
    # Nested stages themselves can leak by subtraction; hide adjacent values if the gap is small.
    for a,b in zip(stages,stages[1:]):
        if a["status"]=="ok" and b["status"]=="ok" and 0 < a["count"]-b["count"] < MIN_COHORT:
            a.pop("count"); a["status"]="suppressed"; a["message"]="Withheld to reduce differencing risk."
    return {"quality":quality,"audit":audit,"coverage":coverage,"top_diagnosis_codes":diagnoses,
            "top_drugs":drugs,"top_lab_codes":labs,"hba1c_max_distribution":bins,
            "research_result":count(db,RESEARCH_QUERY),"cohort_stages":stages}

def dashboard_profile(db):
    """Keep exact ingestion statistics local when the entire cohort is small."""
    report = normalized_profile(db)
    if report["quality"]["patients"]["accepted"] < MIN_COHORT:
        report["quality"] = {}
        report["audit"] = []
    return report


def write_report(db, output, raw=None):
    """Write only aggregate metrics to JSON; parent folder is local and ignored by Git."""
    p=Path(output); p.parent.mkdir(parents=True,exist_ok=True)
    if p.suffix.lower() in {".key", ".sqlite", ".sqlite3", ".db", ".csv"}:
        raise ValueError("Use a separate JSON file for the report.")
    if p.resolve() == Path(db).resolve() or (raw and any(
            p.resolve() == (Path(raw) / f"{table}.csv").resolve() for table in FILES)):
        raise ValueError("Report path must differ from the database and source files.")
    report=normalized_profile(db)
    if raw:
        report["raw_profile"]=raw_profile(raw)
    p.write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding="utf-8")
    return report
