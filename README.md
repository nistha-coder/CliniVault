# 🩺 CliniVault

**1.89 million records. Four CSVs. One question about diabetes care.**

[**Open the live dashboard**](https://clinivault-live.onrender.com/) · [Try the filters](https://clinivault-live.onrender.com/#cohort) · [Quick start](#quick-start) · [API](#api) · [Deploy on Render](#deploy-on-render)

CliniVault turns four synthetic healthcare CSVs into a searchable SQLite database. Researchers combine diagnoses, prescriptions and lab results to count matching patients without seeing individual records.

| Synthetic patients | Source records | Duplicates removed | Rows rejected |
| ---: | ---: | ---: | ---: |
| 3,539 | 1,891,032 | 1,355 | 14,710 |

## 🔎 From 382 patients to 66

1. Open the [cohort builder](https://clinivault-live.onrender.com/#cohort) and select **Clear filters**.
2. Enter `44054006` in **Diagnosis** and click **Run count**. **382 patients** have a recorded diagnosis of type 2 diabetes.
3. Select **Reset benchmark**, then **Run count** again. **66 patients** meet all three criteria below.

| Filter | What qualifies |
| --- | --- |
| Diagnosis | Type 2 diabetes recorded at any time |
| Medication and age | Age 18 or older at the first metformin prescription |
| Lab result | HbA1c above 5.7% on a later calendar day |

Each patient counts once, even with repeated tests. An independent scan of the source CSVs also returned **66**. [See verification results](docs/TEST_RESULTS.md)

## Explore the dashboard

- [**Cohort builder**](https://clinivault-live.onrender.com/#cohort) — Change the drug, minimum age, lab code, comparison or threshold.
- [**Exploration**](https://clinivault-live.onrender.com/#eda) — Compare patient coverage, common diagnoses, medications and HbA1c distributions.
- [**Data quality**](https://clinivault-live.onrender.com/#quality) — Inspect missing values, normalization rules, duplicates and rejection reasons.

**Privacy limits** — The cohort API withholds counts below 10, including zero. Overlapping queries can still reveal information. Use synthetic data only.

## Quick start

Local setup requires **Git and Python 3.10+**. No API keys or third-party Python packages are required.

```sh
git clone https://github.com/nistha-coder/CliniVault.git
cd CliniVault
```

Download the four public CSVs from [Synthea Coherent on AWS](https://registry.opendata.aws/synthea-coherent-data/) or extract the supplied archive. Place these files directly in `data/coherent-clinical-data-csv/`.

[`patients.csv`](https://synthea-open-data.s3.amazonaws.com/coherent/unzipped/csv/patients.csv) · [`conditions.csv`](https://synthea-open-data.s3.amazonaws.com/coherent/unzipped/csv/conditions.csv) · [`medications.csv`](https://synthea-open-data.s3.amazonaws.com/coherent/unzipped/csv/medications.csv) · [`observations.csv`](https://synthea-open-data.s3.amazonaws.com/coherent/unzipped/csv/observations.csv)

```sh
python -m clinivault build --data "data/coherent-clinical-data-csv"
python -m clinivault serve
```

Open [localhost:8000](http://127.0.0.1:8000/). On Windows, you can replace `python -m clinivault` with `.\clinivault.cmd`. Keep CSVs, databases, audit logs and privacy keys out of Git.

## API

| Method | Endpoint | Returns |
| --- | --- | --- |
| GET | [`/api/health`](https://clinivault-live.onrender.com/api/health) | Service readiness |
| GET | [`/api/research`](https://clinivault-live.onrender.com/api/research) | Benchmark count |
| POST | `/api/cohort` | Custom count or a suppression message |
| GET | [`/api/quality`](https://clinivault-live.onrender.com/api/quality) | Aggregate statistics and data quality checks |

Try the diabetes query in Bash with curl.

```bash
curl 'https://clinivault-live.onrender.com/api/cohort' -H 'Content-Type: application/json' -d '{"diagnosis":"44054006"}'
```

<details>
<summary><strong>Full benchmark JSON and verification commands</strong></summary>

Send this JSON to `POST /api/cohort` to reproduce the 66-patient result.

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

Run the fixture tests without downloading the dataset. After a local build, use `verify` to compare SQLite with the source files.

```sh
python -m unittest discover -s tests
python -m clinivault verify --data "data/coherent-clinical-data-csv"
```

</details>

## Deploy on Render

Create a [Python Web Service](https://dashboard.render.com/) from `main`. Leave the root directory blank. Render supplies the port and hostname.

| Setting | Value |
| --- | --- |
| Build command | `pip install -r requirements-render.txt && python -m clinivault.render_build` |
| Start command | `python -m clinivault.hosted` |
| Health check | `/api/health` |

The build downloads and verifies the public CSVs, then creates a date-shifted database. Waitress serves the interactive dashboard and API. The `docs/` folder contains a static snapshot.

## Under the hood

**Python · SQLite · HTML · CSS · JavaScript**

[Technical guide](GUIDE.md) · [Database schema](clinivault/schema.sql) · [Query logic](clinivault/query.py) · [Data analysis](docs/EDA.md) · [Design & AI log](docs/CliniVault-Design-and-AI-Log.pdf)

Data adapted from [Synthea Coherent](https://registry.opendata.aws/synthea-coherent-data/), © 2021 The MITRE Corporation, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). CliniVault normalizes records, replaces identifiers and shifts dates in the hosted build.
