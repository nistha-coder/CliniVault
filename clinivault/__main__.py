"""CLI entry point: one command for reusable ingestion, plus local exploration."""
import argparse
import csv
import sqlite3
import json
import sys
from pathlib import Path
from .pipeline import build
from .query import count, RESEARCH_QUERY
from .eda import write_report
from .server import serve
from .reference import verify

DB="outputs/clinical.sqlite"
KEY="outputs/privacy.key"

def main():
    p=argparse.ArgumentParser(description="CliniVault: synthetic, privacy-first clinical research.")
    sub=p.add_subparsers(dest="command",required=True)
    b=sub.add_parser("build",help="Ingest all four CSVs into one private SQLite DB")
    b.add_argument("--data",required=True,help="Folder containing patients.csv, conditions.csv, medications.csv, observations.csv")
    b.add_argument("--shift-dates", action="store_true", help="Apply a stable per-patient day offset across all tables")
    b.add_argument("--db",default=DB,help="Output DB path (default: outputs/clinical.sqlite)")
    b.add_argument("--key",default=KEY,help="Local HMAC secret; keep private and reuse for stable IDs")
    b.add_argument("--unit-catalog",help="Trusted optional JSON overriding or extending known lab schema")
    b.add_argument("--drug-catalog",help="Trusted optional JSON overriding or extending RxNorm ingredient map")
    q=sub.add_parser("query",help="Run a count-only query; default is the assignment benchmark")
    q.add_argument("--db",default=DB)
    q.add_argument("--json",help="Validated query object; omit to run the benchmark")
    e=sub.add_parser("eda",help="Write aggregate EDA (optionally include raw exact-duplicate review)")
    e.add_argument("--db",default=DB)
    e.add_argument("--data",help="Optional raw CSV directory")
    e.add_argument("--out",default="outputs/eda.json")
    s=sub.add_parser("serve",help="Launch the local dashboard and JSON API")
    s.add_argument("--db",default=DB)
    s.add_argument("--port",type=int,default=8000)
    d=sub.add_parser("demo",help="Run benchmark (if built) and bad-input tests against synthetic fixtures")
    d.add_argument("--db",default=DB)
    v=sub.add_parser("verify",help="Independent raw-CSV benchmark comparison")
    v.add_argument("--data",required=True)
    v.add_argument("--db",default=DB)
    args=p.parse_args()
    try:
        if args.command=="build":
            stats=build(args.data,args.db,args.key,args.unit_catalog,args.drug_catalog,
                        lambda t,v: print(f"{t}: {v['input_rows']:,} read | {v['accepted']:,} kept | {v['duplicates']:,} duplicates | {v['rejected']:,} rejected",flush=True), shift_dates=args.shift_dates)
            print("Integrity checks passed. Research result:")
            print(json.dumps(count(args.db,RESEARCH_QUERY),indent=2))
        elif args.command=="query":
            print(json.dumps(count(args.db,json.loads(args.json) if args.json else RESEARCH_QUERY),indent=2))
        elif args.command=="eda":
            write_report(args.db,args.out,args.data)
            print(f"Aggregate EDA saved to {args.out}")
        elif args.command=="serve":
            serve(args.db,args.port)
        elif args.command=="verify":
            result=verify(args.data,args.db)
            print(json.dumps(result,indent=2))
            return 1 if result["agreement"] is False else 0
        elif args.command=="demo":
            if Path(args.db).is_file():
                print("Research question:",json.dumps(count(args.db,RESEARCH_QUERY)),flush=True)
            print("Synthetic checks: wrong unit, impossible date, unknown patient and NaN must be rejected.")
            print("Patient filters must return HTTP 400. Counts below ten must be withheld.", flush=True)
            # unittest discovers the generated test fixtures; no real dataset is needed.
            import unittest
            suite=unittest.defaultTestLoader.discover(str(Path(__file__).resolve().parent.parent/"tests"))
            return 0 if unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful() else 1
    except (UnicodeError, csv.Error, sqlite3.Error, OSError):
        print("Error reading input or accessing storage. Check CSV format, encoding, paths and permissions.", file=sys.stderr)
        return 1
    except ValueError as e:
        # Do not print raw CSV rows, keys or database contents.
        print(f"Error: {e}",file=sys.stderr)
        return 1
    return 0

if __name__=="__main__":
    raise SystemExit(main())
