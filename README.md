# 🩺 CliniVault

**Four clinical CSVs. One research question. 66 matching patients.**

[Live dashboard](https://clinivault-live.onrender.com/) · [Quick start](#quick-start) · [API](#api) · [Data analysis](docs/EDA.md) · [Design & AI log](docs/CliniVault-Design-and-AI-Log.pdf)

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
| [Hosted dashboard](https://clinivault-live.onrender.com/) | See the 66-patient benchmark and dataset totals |
| [Cohort builder](https://clinivault-live.onrender.com/#cohort) | Combine age, diagnosis, medication and lab filters |
| [Exploration](https://clinivault-live.onrender.com/#eda) | Compare patient coverage across the four tables |
| [Data quality](https://clinivault-live.onrender.com/#quality) | Review normalization rules, rejected rows and duplicates |

**Try it live.** Open the cohort builder and select **Run count** for the default result of **66**. Select **Clear filters**, enter `44054006` in **Diagnosis**, then run again to see **382** patients with type 2 diabetes. Select **Reset benchmark** to restore the original filters.

## Deploy the interactive dashboard on Render

In the [Render dashboard](https://dashboard.render.com/), create a **Web Service** from this repository or update an existing Python Web Service. A Static Site can only serve the snapshot.

| Setting | Value |
| --- | --- |
| Branch | `main` |
| Runtime | Python 3 |
| Root directory | Leave blank |
| Build command | `pip install -r requirements-render.txt && python -m clinivault.render_build` |
| Start command | `python -m clinivault.hosted` |
| Health check | `/api/health` |

Render supplies the port and hostname automatically. Each build downloads four public synthetic CSVs, verifies their SHA-256 hashes and builds a read-only query database. Allow several minutes. No private uploads, API keys or persistent disk are required.

1. Open the Web Service URL and select **Cohort builder → Run count**. Expect **66**.
2. Select **Clear filters**, enter `44054006` in **Diagnosis** and select **Run count**. Expect **382**.
3. Use **Reset benchmark** to restore the original criteria.

The public service is for synthetic data only. It exposes the same API paths listed below. Use the Web Service URL in place of `http://127.0.0.1:8000`.

Data adapted from [Synthea Coherent](https://registry.opendata.aws/synthea-coherent-data/), © 2021 The MITRE Corporation, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The hosted build normalizes, pseudonymizes and shifts dates.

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

## API

| Method | Endpoint | Purpose |
| --- | --- | --- |
| GET | [`/api/health`](https://clinivault-live.onrender.com/api/health) | Check service readiness |
| GET | [`/api/research`](https://clinivault-live.onrender.com/api/research) | Run the benchmark query |
| POST | `/api/cohort` | Count patients matching custom filters |
| GET | [`/api/quality`](https://clinivault-live.onrender.com/api/quality) | Inspect aggregate data quality and rule counts |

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
