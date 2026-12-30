# 🩺 CliniVault

**Four clinical CSVs. One research question. 66 matching patients.**

[Live dashboard](https://clinivault.onrender.com/) · [Quick start](#quick-start) · [Local API](#local-api) · [Data analysis](docs/EDA.md) · [Design & AI log](docs/CliniVault-Design-and-AI-Log.pdf)

CliniVault turns synthetic clinical records into a searchable SQLite database. Combine diagnoses, medications and lab results to count patients without displaying individual records.

## 🔍 Where did 66 come from?

The benchmark counts each patient once if they meet all three conditions.

- **Diagnosis** — Type 2 diabetes recorded at any time (SNOMED CT `44054006`).
- **Medication** — At least 18 years old on the date of their first metformin prescription.
- **Lab result** — HbA1c above 5.7% (LOINC `4548-4`) on a later day. Same-day tests don’t count.

An independent Python scan of the source files and both SQLite builds returned **66 patients**. [See verification results](docs/TEST_RESULTS.md)

| Source rows | Retained | Duplicates | Rejected |
| ---: | ---: | ---: | ---: |
| 1,891,032 | 1,874,967 | 1,355 | 14,710 |

## Dashboard

| View | What you can explore |
| --- | --- |
| [Hosted dashboard](https://clinivault.onrender.com/) | Verified counts, quality checks and examples of invalid requests |
| [Local cohort builder](http://127.0.0.1:8000/#cohort) | Combine age, diagnosis, medication and lab filters |
| [Local data analysis](http://127.0.0.1:8000/#eda) | Compare patient coverage across the four tables |
| [Local ingestion report](http://127.0.0.1:8000/#quality) | Review normalization rules, rejected rows and duplicates |

The hosted dashboard uses precomputed results. Start the local server below to run your own queries.

## Quick start

**Requirements** — Git, Python 3.10+ and the separately supplied `coherent-clinical-data-csv.zip`. The project uses only the Python standard library.

**1. Clone the repository**

```sh
git clone https://github.com/nistha-coder/CliniVault.git
cd CliniVault
```

**2. Extract the dataset** into `data/coherent-clinical-data-csv/`. The folder you pass to `--data` must directly contain these files.

- `patients.csv` — demographics and birth dates
- `conditions.csv` — diagnosis codes
- `medications.csv` — prescriptions and start dates
- `observations.csv` — lab values, units and test dates

**3. Build the database and start the server**

```sh
python -m clinivault build --data "data/coherent-clinical-data-csv"
python -m clinivault serve
```

Open [the local workspace](http://127.0.0.1:8000/). On Windows, you can replace `python -m clinivault` with `.\clinivault.cmd`.

## Local API

| Method | Endpoint | Purpose |
| --- | --- | --- |
| GET | [`/api/health`](http://127.0.0.1:8000/api/health) | Check service readiness |
| GET | [`/api/research`](http://127.0.0.1:8000/api/research) | Run the benchmark query |
| POST | `/api/cohort` | Count patients matching custom filters |
| GET | [`/api/quality`](http://127.0.0.1:8000/api/quality) | Inspect aggregate data quality and rule counts |

**Try the benchmark** by sending this JSON to `POST /api/cohort` with `Content-Type: application/json`.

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

Change `min_age` to `40` to narrow the cohort. Counts below 10, including zero, are withheld. The API rejects unknown fields and raw SQL.

## Verify the results

Run these commands in a second terminal from the project root.

```sh
python -m clinivault verify --data "data/coherent-clinical-data-csv"
python -m unittest discover -s tests
```

- **Verify** compares the database answer with an independent scan of the CSVs.
- **Tests** use small fixtures and run without the full dataset.
- **Privacy** — Keep the CSVs, database, audit logs and `outputs/privacy.key` local. Count suppression alone cannot prevent disclosure through overlapping queries. Use synthetic data only.

[Technical guide](GUIDE.md) · [Optional date shifting](GUIDE.md#optional-date-shifting) · [Database schema](clinivault/schema.sql) · [Query logic](clinivault/query.py)
