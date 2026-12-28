# CliniVault — Mini Clinical Data Platform

A reproducible, privacy-conscious clinical research platform for **Dumroo Hackathon 2026, Problem 3**. The source dataset is MITRE Coherent Data Set (CC BY 4.0); the supplied records are synthetic. No source CSVs, patient records, generated database, or secrets are included.

## Judge walkthrough

Download the repository and open [docs/index.html](docs/index.html) in a browser for a standalone snapshot of the benchmark, five bad-input cases and quality statistics. For live queries, build locally and start the server below. The public repository contains no patient database.

See the [requirement checklist](docs/CHECKLIST.md) and [one-page design and AI log](docs/CliniVault-Design-and-AI-Log.pdf).

## 1. Run it in VS Code (Windows / macOS / Linux)

Install Python 3.10 or newer. Open the extracted project folder in VS Code, then open **Terminal → New Terminal**. No paid services or API keys are needed. All modules use Python's standard library.

Extract the provided `coherent-clinical-data-csv.zip` separately. You should have this directory (you may use an absolute path instead):

```text
clinivault-clinical-data-platform/
├── clinivault/
├── tests/
├── docs/
├── data/
│   └── coherent-clinical-data-csv/   ← extract locally, never upload
│       ├── patients.csv
│       ├── conditions.csv
│       ├── medications.csv
│       └── observations.csv
├── .gitignore
└── README.md
```

If extraction creates two nested folders with the same name, pass the inner folder containing all four CSVs. On Windows, if the launcher reports no installation, install Python 3.10+ or use the full path to an existing interpreter.

On Windows, you can replace `python -m clinivault` in any command with `.\clinivault.cmd`. The launcher tries Python, the Windows Python launcher, and finally the local Codex runtime if present. Relative paths use the project root. For example, if you extracted the data beside this project, run

```powershell
.\clinivault.cmd build --data "..\coherent-clinical-data-csv\coherent-clinical-data-csv" --shift-dates
.\clinivault.cmd demo
.\clinivault.cmd serve
```

**Step 1 — One-command ingestion** (use `python` or `py` on Windows):

```bash
python -m clinivault build --data "data/coherent-clinical-data-csv"
```

This creates the ignored local `outputs/clinical.sqlite` database and a random `outputs/privacy.key` (never upload either). It prints each table's accepted/rejected/duplicate counts and the research answer. The folder is a parameter, so another folder with the same schema works without code changes. For alternate outputs use `--db path/to/db.sqlite --key path/to/privacy.key`. Build may take several minutes due to nearly two million rows, depending on hardware.

**Step 2 — EDA and independent verification**

```bash
python -m clinivault eda --data "data/coherent-clinical-data-csv"
python -m clinivault verify --data "data/coherent-clinical-data-csv"
```

The actual supplied-dataset findings are in [EDA.md](docs/EDA.md) and [EDA-aggregates.json](docs/EDA-aggregates.json). The first command saves an aggregate `outputs/eda.json` including exact raw duplicates, blank field counts, input date formats, transformations, rejection reasons, patient coverage, frequent diagnoses/drugs/labs, and broad HbA1c bins. It takes another minute or two. The second compares the benchmark against a separate implementation reading the raw CSVs. It is intended for the supplied valid source layout, not for corrupt test data.

**Step 3 — Start the dashboard**

```bash
python -m clinivault serve
```

Open **http://127.0.0.1:8000** in your browser. The dashboard shows the benchmark, records accepted/quarantined, query builder, exploration charts, and quality audit summaries. Stop with Ctrl+C. Use `--port 8001` if needed.

**Step 4 — Demo and tests**

```bash
python -m clinivault demo
```

This runs the real benchmark (if the local DB exists) and all automated tests on independently created synthetic boundary and bad-input fixtures. It does not mutate the real database. See [DEMO.md](docs/DEMO.md) for a suggested recording/walkthrough and [CODE_WALKTHROUGH.md](docs/CODE_WALKTHROUGH.md) for interview preparation. The one-page design submission is [CliniVault-Design-and-AI-Log.pdf](docs/CliniVault-Design-and-AI-Log.pdf).

## 2. Why this design?

```text
Raw CSVs ──► Streaming validation ──► Normalization ──► HMAC pseudonyms
              │                        │                    │
              └─ rejected/duplicate ────┴─► Audit log        ▼
                                                    Private SQLite store
                                                              │
                                          Typed count-only API│
                                                              ▼
                                         k ≥ 10 release gate → dashboard
```

- **SQLite:** one reproducible local database, foreign keys, indexed joins, portable deployment, no credentials or service setup. Bulk indexing after ingestion improves performance. A staging DB is renamed only after row reconciliation, foreign keys and integrity checks pass.
- **Python CSV:** stream each row, not the entire 340 MB archive. The patient ID map is small; event records are inserted incrementally.
- **HMAC-SHA256 keyed tokens:** stable pseudonyms across files and repeated runs with the same key. Domain-separated namespaces, 128-bit hex tokens, random 256-bit key, no original IDs in the database or public outputs. Key must stay private. The database still contains confidential quasi-identifiers (exact dates); it is neither public nor anonymized.
- **Calendar days only:** validate full ISO dates/timestamps, preserve the first ten characters after validation, never shift timezone. Optional blank stop/death dates retained. Invalid required dates, reversed intervals and pre-birth events rejected; no invented dates.
- **Clinical vocabulary:** reviewed static code→ingredient mapping for 161 RxNorm codes (including brand/combination formulations); no strength or form in generic name. A bridge table supports searching individual ingredients in combinations. Unknown codes are rejected until reviewed, except whole-word metformin in an unknown formulation; only metformin membership is inferred in that case. This is a small dataset-specific vocabulary, not a complete drug ontology.
- **Canonical observation units:** frozen catalog of the 155 observed codes (including DALY/QALY/QOLS named measures); numeric values must be finite and belong to known units. Explicit conversion: globulin g/dL→g/L (×10), ALT/AST/ALP [iU]/L→U/L (×1). The eGFR LOINC specification is BSA-normalized; rows labelled plain mL/min are rejected rather than equated without BSA. Text is HMAC-tokenized (no text content leaked), and legitimate unitless categories are retained with their catalog sentinel.
- **Duplicates:** normalized event keys include patient, clinical code, encounter/payer where relevant, calendar dates, and lab results or ingredients; exact and normalized duplicates are audited. Rows identical in the retained clinical projection are collapsed. Distinct same-day tests with different values or encounters remain; repeated identical same-day events may be collapsed, a deliberate limitation for patient-count analysis. Patients: first valid row for each ID is retained; later rows rejected as duplicate IDs, not merged.
- **Data minimization:** identifying name/address/ID values tokenized. Source descriptions, costs, raw coordinates, demographics and raw text observations are not exposed; nonessential analytical fields omitted. Address components including coordinates are represented by a single token. No individual record endpoint.
- **Audit:** one private ledger row per removed record, with table, action, reason and opaque row token. It can be matched by an authorized owner with the private key and source row ordinal, not by researchers. Transformation rules use accepted-row counters; multiple rules can apply to one row. Only aggregate rule counts leave the database. `input = accepted + duplicates + rejected` is asserted per source table.
- **Extra feature:** cohort exploration workspace and explainable quality/EDA summaries, inspired by needing to show researchers why data was excluded rather than only delivering a number.

### Optional date shifting

```bash
python -m clinivault build --data "data/coherent-clinical-data-csv" --shift-dates --db outputs/shifted.sqlite
python -m clinivault verify --data "data/coherent-clinical-data-csv" --db outputs/shifted.sqlite
python -m clinivault serve --db outputs/shifted.sqlite
```

The same key and patient ID give a repeatable offset of 1 to 180 days forward or backward. All dates move together across all four files, including birth, death and interval endpoints. Age at each prescription is calculated before shifting to preserve the birthday rule across leap years. Calendar trends across patients can change. Shifted data remains private. An offset outside the supported calendar aborts the build and leaves any existing database intact.

## 3. API

Local read-only JSON endpoints:

| Method | Path | Purpose |
|---|---|---|
| GET | / | Research workspace |
| GET | /api/research | Assignment benchmark |
| POST | /api/cohort | Typed count by diagnosis, drug, lab or combinations |
| GET | /api/quality | Aggregate EDA and rule counts (local synthetic operator diagnostics) |
| GET | /api/health | Service readiness |

Example for the assignment:
```json
{
  "diagnosis": "44054006",
  "drug": "metformin",
  "min_age": 18,
  "lab_code": "4548-4",
  "operator": ">",
  "value": 5.7,
  "after_first_drug": true
}
```

Optional fields: diagnosis (SNOMED code), generic drug OR rxnorm (code), lab_code (LOINC or catalogued outcome code), min_age (integer 0–125, requires drug), operator/value (requires lab code), after_first_drug (requires both lab and drug). Without operator/value, a code matches any retained observation. Numeric thresholds use that code's canonical unit. Comparison operators are limited to =, >, >=, <, <=. Unknown keys are rejected, including patient ID, exact address, date of birth, and arbitrary SQL.

Use the command line without starting the server:
```bash
python -m clinivault query
```
You can use the dashboard to run custom queries, or use an HTTP client with POST JSON. Results under 10 (including zero) are withheld, never returned as a number.

## 4. Query correctness

- Filter medications by ingredient membership (metformin), take **MIN(start_date)** per patient before any age filter.
- Determine exact age on that day: subtract years, then subtract one if birthday has not occurred yet in that calendar year. Age exactly 18 qualifies.
- Require an existing diagnosis 44054006, any date.
- Require an existing numeric LOINC 4548-4 result **strictly greater than 5.7** with test date **strictly later** than the first metformin date.
- Count one row per patient; `EXISTS` avoids multiplicative many-to-many joins. The private SQL query uses bound parameters and fixed whitelisted operators.
- The raw reference implementation uses Python sets instead of SQL to independently confirm the result.

## 5. Code map / explain it during the interview

| File | Responsibility |
|---|---|
| `clinivault/__main__.py` | CLI arguments and command dispatch |
| `clinivault/normalize.py` | Pure date, HMAC, unit, numeric and generic normalization |
| `clinivault/pipeline.py` | Streaming ingestion, validation, row audit and atomic commit |
| `clinivault/schema.sql` | Private relational schema & foreign keys |
| `clinivault/unit_catalog.json` / `drug_catalog.json` | Reviewed schema-level vocabulary (not patient data); JSON cannot contain comments |
| `clinivault/query.py` | Input validation, SQL, release gate |
| `clinivault/eda.py` | Raw and normalized descriptive aggregate analysis |
| `clinivault/reference.py` | Independent benchmark cross-check |
| `clinivault/server.py` | Local HTTP API and safety constraints |
| `clinivault/dashboard.html` | Responsive, aggregate-only dashboard |
| `tests/test_pipeline.py` | End-to-end artificial fixtures and abuse/boundary tests |
| `docs/` | Design, EDA findings, demo plan and code explanation |

## 6. Privacy limitations / deployment

Minimum count is necessary but **not sufficient**: someone can query two large overlapping cohorts and subtract results to learn a single person's membership. See the design note for proposed defenses. This prototype deliberately binds to localhost, enforces request schema and read-only queries, restricts request size, and rejects non-local browser origins. It is not HIPAA/GDPR compliant or production-ready. Do not expose its database, audit trail or secret key, even though the training data is synthetic.

For new data layout vocabulary, pass optional reviewed `--unit-catalog` / `--drug-catalog` JSON files using the same structure as the included catalogs. No guessing of incompatible units or unknown ingredient mappings is allowed. Do not use real patient data.

## 7. GitHub submission

Name: `clinivault-clinical-data-platform` or `clinical-data-platform`.
Only commit source and documentation (the `.gitignore` blocks data, ZIPs, private outputs, secrets, DBs and caches).

```bash
git init
git add .
git status
git commit -m "Build privacy-first clinical data pipeline"
```

**Check git status** before pushing: it must contain no raw or derived patient-level data, SQLite files, private audit ledger or secret. The aggregate results in the docs are computed from the provided synthetic dataset; no individual records are included.

Data source: MITRE, Coherent Data Set (CC BY 4.0), supplied with Dumroo Hackathon 2026. This project is designed and tested only for synthetic source data.
