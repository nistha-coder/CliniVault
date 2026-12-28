"""Streaming CSV ingestion, validation, normalization and private audit.

The pipeline reads patients first, then uses a memory-efficient patient lookup
for referential integrity. It commits a single staging database atomically.
"""
import csv
from datetime import date, timedelta
import json
import os
import re
import secrets
import sqlite3
from collections import Counter
from pathlib import Path
from . import normalize as n

HERE = Path(__file__).parent
FILES = {
    "patients": ("Id", "BIRTHDATE", "DEATHDATE", "SSN", "DRIVERS", "PASSPORT", "PREFIX",
                 "FIRST", "LAST", "SUFFIX", "MAIDEN", "ADDRESS", "CITY", "STATE", "COUNTY",
                 "ZIP", "LAT", "LON", "BIRTHPLACE"),
    "conditions": ("START", "STOP", "PATIENT", "ENCOUNTER", "CODE", "DESCRIPTION"),
    "medications": ("START", "STOP", "PATIENT", "PAYER", "ENCOUNTER", "CODE", "DESCRIPTION"),
    "observations": ("DATE", "PATIENT", "ENCOUNTER", "CODE", "DESCRIPTION", "VALUE", "UNITS", "TYPE"),
}

# Report only schema labels. Extra source headers may contain arbitrary text.
PROFILE_FIELDS = set().union(*FILES.values()) | {
    "BASE_COST", "PAYER_COVERAGE", "DISPENSES", "TOTALCOST", "REASONCODE",
    "REASONDESCRIPTION", "MARITAL", "RACE", "ETHNICITY", "GENDER",
    "HEALTHCARE_EXPENSES", "HEALTHCARE_COVERAGE",
}


def load_key(path):
    """Keep the randomly generated 256-bit secret outside version control.
    Reusing it preserves the same pseudonyms across repeat builds.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        # O_EXCL prevents overwriting a key created by a concurrent process.
        try:
            with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as f:
                f.write(secrets.token_bytes(32))
        except FileExistsError:
            pass
    key = path.read_bytes()
    if len(key) != 32:
        raise ValueError("Key must be exactly 32 bytes; do not edit the generated key.")
    return key

def catalog(path, default):
    # Optional trusted schema metadata supports previously unseen codes without guessing.
    if path is None:
        return default
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("Catalog must be a JSON object.")
    return {**default, **data}

def build(data_dir, db_path, key_path, unit_catalog=None, drug_catalog=None, progress=None, *, shift_dates=False):
    """Build using any folder containing the four source CSVs.

    Database replaces the old version only after integrity checks succeed.
    Database stores private pseudonymized data; API never exposes raw tables.
    """
    data_dir, db_path = Path(data_dir), Path(db_path)
    protected = {(data_dir / f"{name}.csv").resolve() for name in FILES}
    protected.add(Path(key_path).resolve())
    if db_path.resolve() in protected:
        raise ValueError("Database path must differ from the key and source files.")
    db_path.parent.mkdir(parents=True, exist_ok=True)
    for name in FILES:
        if not (data_dir / f"{name}.csv").is_file():
            raise ValueError(f"Missing required source: {name}.csv")
    key = load_key(key_path)
    units, drugs = catalog(unit_catalog, n.UNITS), catalog(drug_catalog, n.DRUGS)
    if any(not re.fullmatch(r"[A-Z0-9][A-Z0-9._-]{0,29}", k) for k in units):
        raise ValueError("Lab catalog keys must be safe clinical codes.")
    if any(not isinstance(spec, dict) or spec.get("type") not in ("numeric", "text")
           or not isinstance(spec.get("unit"), str) for spec in units.values()):
        raise ValueError("Each lab requires a numeric or text type and a unit string.")
    for code, label in drugs.items():
        if (not re.fullmatch(r"[0-9]{1,20}", code) or not isinstance(label, str)
                or any(not re.fullmatch(r"[a-z0-9][a-z0-9 -]{0,79}", part)
                       or part != part.strip() for part in label.split(" / "))):
            raise ValueError("Drug catalog requires numeric codes and lowercase generic names.")
    # Overrides are trusted configuration but cannot redefine benchmark units/ingredient.
    if units.get("4548-4") != {"type": "numeric", "unit": "%"} or drugs.get("860975") != "metformin":
        raise ValueError("The benchmark HbA1c unit and metformin mapping cannot be overridden.")
    tmp = db_path.with_name(db_path.name + ".building")
    if tmp.exists():
        raise ValueError("A staging build already exists; remove it only if no other build is running.")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    os.close(fd)
    con = sqlite3.connect(tmp)
    patient_map = {}  # Raw IDs exist only in RAM; never output or persist them.
    stats = {}
    try:
        con.executescript((HERE / "schema.sql").read_text())
        # MEMORY journaling is safe for a disposable staging DB, and speeds bulk loading.
        con.execute("PRAGMA journal_mode=MEMORY")
        con.execute("PRAGMA synchronous=OFF")
        con.execute("PRAGMA cache_size=-64000")  # 64 MiB cache; not the whole dataset.
        con.execute("BEGIN")
        for table, required in FILES.items():
            summary = {"input_rows": 0, "accepted": 0, "rejected": 0, "duplicates": 0,
                       "blank_fields": Counter(), "rules": Counter(), "date_formats": Counter()}
            stats[table] = summary
            path = data_dir / f"{table}.csv"
            with path.open(encoding="utf-8-sig", newline="") as f:
                reader = csv.DictReader(f, strict=True)
                if reader.fieldnames is None or len(set(reader.fieldnames)) != len(reader.fieldnames) or not set(required) <= set(reader.fieldnames):
                    raise ValueError(f"Missing or duplicate required header in {table}.csv")
                for pos, values in enumerate(reader.reader, 1):
                    summary["input_rows"] += 1
                    try:
                        if len(values) != len(reader.fieldnames):
                            raise n.BadRow("malformed_csv_row")
                        row = dict(zip(reader.fieldnames, values))
                        r = {k: n.clean(v) for k, v in row.items()}
                        summary["blank_fields"].update(k for k,v in r.items() if not v and k in PROFILE_FIELDS)
                        for field in ("START", "STOP", "DATE", "BIRTHDATE", "DEATHDATE"):
                            if r.get(field):
                                summary["date_formats"]["date" if len(r[field]) == 10 else "timestamp"] += 1
                        changes = process(con, key, table, r, patient_map, units, drugs, shift_dates)
                        summary["accepted"] += 1
                        if shift_dates:
                            changes.append("dates_shifted")
                        summary["rules"].update(changes)
                    except n.BadRow as ex:
                        reason = str(ex)
                        action = "duplicate" if reason.startswith("duplicate_") else "rejected"
                        summary["duplicates" if action == "duplicate" else "rejected"] += 1
                        summary["rules"][reason] += 1
                        # HMAC of row position and table gives a traceable but nonpublic locator.
                        # With the original file and secret, an authorized owner can reproduce it.
                        con.execute("INSERT INTO audit_log VALUES (?,?,?,?)",
                                    (n.token(key, "audit:" + table, pos), table, action, reason))
            if progress:
                progress(table, summary)
        # Build search indexes AFTER inserting: faster than maintaining them on each row.
        con.executescript("""
        CREATE INDEX cond_code_patient ON conditions(code, patient_id);
        CREATE INDEX ingredient_date ON drug_ingredients(ingredient, patient_id, start_date);
        CREATE INDEX medication_age ON medications(patient_id, start_date, age_at_start);
        CREATE INDEX medication_rxnorm ON medications(rxnorm, patient_id, start_date);
        CREATE INDEX obs_patient_code_date ON observations(patient_id, code, test_date, numeric_value);
        CREATE INDEX obs_code_value ON observations(code, numeric_value, patient_id);
        CREATE INDEX audit_reason ON audit_log(source, reason);
        """)
        for table, s in stats.items():
            removed = s["duplicates"] + s["rejected"]
            audited = con.execute("SELECT COUNT(*) FROM audit_log WHERE source=?", (table,)).fetchone()[0]
            stored = con.execute("SELECT COUNT(*) FROM " + table).fetchone()[0]
            if audited != removed or stored != s["accepted"] or stored + audited != s["input_rows"]:
                raise RuntimeError(f"Row reconciliation failed for {table}")
        if con.execute("PRAGMA foreign_key_check").fetchone() is not None:
            raise RuntimeError("Foreign key verification failed")
        if con.execute("PRAGMA quick_check").fetchone()[0] != "ok":
            raise RuntimeError("Database integrity verification failed")
        con.execute("INSERT INTO metadata VALUES (?,?)", ("quality", json.dumps(stats)))
        con.execute("INSERT INTO metadata VALUES (?,?)", ("units", json.dumps(units)))
        con.execute("INSERT INTO metadata VALUES (?,?)", ("drugs", json.dumps(drugs)))
        con.commit()
        con.close()
        os.replace(tmp, db_path)
        return stats
    except BaseException:
        con.close()
        tmp.unlink(missing_ok=True)
        raise

def shifted(day, offset):
    if not day or not offset:
        return day
    try:
        return (date.fromisoformat(day) + timedelta(days=offset)).isoformat()
    except OverflowError:
        raise ValueError("Date shift exceeds supported calendar range.") from None


def process(con, key, table, r, patient_map, units, drugs, shift_dates=False):
    """Normalize one row; return successful transformation counters.
    Any BadRow is handled by build() with a rejection audit entry.
    """
    changes = []
    if table == "patients":
        raw_id = r["Id"]
        if not raw_id:
            raise n.BadRow("missing_patient_id")
        birth, death = n.day(r["BIRTHDATE"]), n.day(r["DEATHDATE"], optional=True)
        if death and death < birth:
            raise n.BadRow("death_before_birth")
        if raw_id in patient_map:
            raise n.BadRow("duplicate_patient_id")
        pid = n.token(key, "patient", raw_id)
        offset = 0
        if shift_dates:
            seed = int(n.token(key, "date_shift", raw_id), 16)
            offset = (1 + seed % 180) * (1 if seed & 256 else -1)
        # Group name/address components into opaque stable surrogates.
        name = " ".join(r[k] for k in ("PREFIX", "FIRST", "LAST", "SUFFIX")).strip()
        address = "|".join(r[k] for k in ("ADDRESS", "CITY", "STATE", "COUNTY", "ZIP", "LAT", "LON"))
        con.execute("INSERT INTO patients VALUES (?,?,?,?,?,?,?,?,?,?)",
                    (pid,shifted(birth, offset),shifted(death, offset),n.token(key,"name",name),n.token(key,"maiden",r["MAIDEN"]),
                     n.token(key,"address",address),n.token(key,"birthplace",r["BIRTHPLACE"]),
                     n.token(key,"ssn",r["SSN"]),n.token(key,"drivers",r["DRIVERS"]),
                     n.token(key,"passport",r["PASSPORT"])))
        patient_map[raw_id] = (pid,birth,offset)
        return ["patient_identifiers_tokenized"] + (["missing_death_retained"] if not death else [])
    if r["PATIENT"] not in patient_map:
        raise n.BadRow("unknown_patient")
    pid,birth,offset = patient_map[r["PATIENT"]]
    # Source includes three named health-outcome measures (DALY/QALY/QOLS).
    # Known catalog codes may be non-LOINC. Do not discard them solely for syntax.
    if table == "observations" and r["CODE"] in units:
        cid = r["CODE"]
    else:
        cid = n.code(r["CODE"])
        if table != "observations" and not cid.isdigit():
            raise n.BadRow("invalid_or_missing_code")
    encounter = n.token(key,"encounter",r["ENCOUNTER"])
    if not encounter:
        changes.append("missing_encounter_retained")
    start = n.day(r["DATE"] if table == "observations" else r["START"])
    if start < birth:
        raise n.BadRow("event_before_birth")
    if len(r["DATE"] if table == "observations" else r["START"]) > 10:
        changes.append("timestamp_to_calendar_day")
    if table in ("conditions", "medications"):
        stop = n.day(r["STOP"], optional=True)
        if stop and stop < start:
            raise n.BadRow("stop_before_start")
        if not stop:
            changes.append("missing_stop_retained")
        elif len(r["STOP"]) > 10:
            changes.append("stop_timestamp_to_calendar_day")
        stop = shifted(stop, offset)
    if table == "medications":
        age = n.age_on(birth, start)
    start = shifted(start, offset)
    if table == "conditions":
        row = (pid, encounter, cid, start, stop)
        sql = "INSERT INTO conditions VALUES (?,?,?,?,?,?) ON CONFLICT(event_id) DO NOTHING"
    elif table == "medications":
        meds = n.ingredients(cid, r["DESCRIPTION"], drugs)
        payer = n.token(key,"payer",r["PAYER"])
        row = (pid, encounter, payer, cid, " / ".join(meds), age, start, stop)
        sql = "INSERT INTO medications VALUES (?,?,?,?,?,?,?,?,?) ON CONFLICT(event_id) DO NOTHING"
        changes.append("drug_ingredients_normalized")
        if not payer:
            changes.append("missing_payer_retained")
    else:
        value, text, unit, converted = n.lab_value(key,cid,r["TYPE"].lower(),r["VALUE"],r["UNITS"],units)
        if converted:
            changes.append("lab_unit_converted")
        if text:
            changes.append("text_value_tokenized")
        row = (pid, encounter, cid, start, value, text, unit, r["TYPE"].lower())
        sql = "INSERT INTO observations VALUES (?,?,?,?,?,?,?,?,?) ON CONFLICT(event_id) DO NOTHING"
    eid = n.event_token(key,table,row)
    cursor = con.execute(sql,(eid,*row))
    if cursor.rowcount == 0:
        raise n.BadRow("duplicate_normalized_record")
    if table == "medications":
        con.executemany("INSERT INTO drug_ingredients VALUES (?,?,?,?)",
                        [(eid,m,pid,start) for m in sorted(set(meds))])
    return changes + ["clinical_identifiers_tokenized"]
