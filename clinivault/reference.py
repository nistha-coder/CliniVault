"""Independent, streaming raw-data benchmark check for the supplied dataset.

Unlike the production SQL, this deliberately uses raw CSVs, Python date
objects and set membership. It is a diagnostic cross-check rather than a
replacement pipeline; bad raw rows must first be reviewed in the audit.
"""
import csv
import re
from pathlib import Path
from datetime import date
from .query import suppress, count, RESEARCH_QUERY

def rows(root, name):
    with (Path(root)/(name+".csv")).open(encoding="utf-8-sig",newline="") as f:
        yield from csv.DictReader(f)

def verify(data_dir, db):
    try:
        return _compare(data_dir, db)
    except (KeyError, TypeError, ValueError, csv.Error):
        raise ValueError("Reference scan failed. Check the source schema, dates and numeric values.") from None


def _compare(data_dir, db):
    birth={r["Id"]:date.fromisoformat(r["BIRTHDATE"]) for r in rows(data_dir,"patients")}
    diagnosed={r["PATIENT"] for r in rows(data_dir,"conditions") if r["CODE"]=="44054006"}
    first={}
    for r in rows(data_dir,"medications"):
        if r["CODE"] == "860975" or re.search(r"\bmetformin\b", r["DESCRIPTION"], re.I):
            start=date.fromisoformat(r["START"][:10])
            pid=r["PATIENT"]
            if pid in birth:
                first[pid]=min(start,first.get(pid,start))
    # Compute exact birthday independently from SQL.
    adults={pid for pid,d in first.items()
            if d.year-birth[pid].year-((d.month,d.day)<(birth[pid].month,birth[pid].day))>=18}
    eligible=adults & diagnosed
    good=set()
    for r in rows(data_dir,"observations"):
        if r["PATIENT"] in eligible and r["CODE"]=="4548-4" and r["UNITS"]=="%" and float(r["VALUE"])>5.7:
            if date.fromisoformat(r["DATE"][:10])>first[r["PATIENT"]]:
                good.add(r["PATIENT"])
    raw=suppress(len(good)); cleaned=count(db,RESEARCH_QUERY)
    # Small cohorts are never exposed; don't report exact equality if suppressed.
    return {"raw_reference":raw,"normalized":cleaned,
            "agreement":raw["count"]==cleaned["count"] if raw["status"]==cleaned["status"]=="ok" else "not_disclosed"}
