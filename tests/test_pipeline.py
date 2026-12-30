"""Artificial fixture and end-to-end tests.

The fixture uses invented IDs and dates, derived only from the supplied layout.
No patient data, real credentials or benchmark answer is embedded in runtime logic.
"""

from contextlib import closing
from datetime import date
from clinivault.eda import raw_profile, normalized_profile, dashboard_profile
import csv
import json
import sqlite3
import tempfile
import threading
import unittest
import urllib.request
import urllib.error

from pathlib import Path
from clinivault.pipeline import build, FILES
from clinivault.query import count, RESEARCH_QUERY, QueryError
from clinivault.normalize import day, age_on, token, BadRow
from clinivault.server import make_handler
from http.server import ThreadingHTTPServer


def write_fixture(root):
    """Twelve qualifying patients and six boundary counterexamples."""

    headers = {k: list(v) for k, v in FILES.items()}
    rows = {k: [] for k in headers}

    def patient(pid, birth="1980-06-15"):
        rows["patients"].append({
            "Id": pid,
            "BIRTHDATE": birth,
            "FIRST": "Invented",
            "LAST": "Person",
            "ADDRESS": "1 Synthetic Lane",
            "SSN": "not-a-real-ssn",
            "DRIVERS": "fake-driver",
            "PASSPORT": "fake-passport",
            "CITY": "Test City",
            "STATE": "TS",
            "ZIP": "00000"
        })

    def diagnosis(pid, date="2022-01-01"):
        rows["conditions"].append({
            "PATIENT": pid,
            "START": date,
            "CODE": "44054006",
            "DESCRIPTION": "Diabetes"
        })

    def drug(pid, date="2020-06-15T23:00:00Z", code="860975"):
        rows["medications"].append({
            "PATIENT": pid,
            "START": date,
            "CODE": code,
            "DESCRIPTION": "Metformin hydrochloride"
        })

    def lab(
        pid,
        date="2020-06-16T00:01:00+05:30",
        value="6.1",
        unit="%",
        code="4548-4"
    ):
        rows["observations"].append({
            "PATIENT": pid,
            "DATE": date,
            "CODE": code,
            "DESCRIPTION": "HbA1c",
            "VALUE": value,
            "UNITS": unit,
            "TYPE": "numeric"
        })

    # Create 12 patients satisfying all research conditions.
    for i in range(12):
        pid = f"qualifier-{i}"

        patient(pid, "2002-06-15" if i == 0 else "1980-06-15")
        diagnosis(pid)
        drug(pid)
        lab(pid)

        # Multiple valid tests must not inflate unique-patient counts.
        lab(pid, "2020-06-17T00:00:00Z", "7.2")

        # A later prescription must not replace the first prescription.
        drug(pid, "2021-06-15T00:00:00Z")

    # Patient without a diabetes diagnosis.
    patient("no-diagnosis")
    drug("no-diagnosis")
    lab("no-diagnosis")

    # Patient aged 17 at the first prescription.
    patient("too-young", "2002-06-16")
    diagnosis("too-young")
    drug("too-young")
    drug("too-young", "2021-06-20")
    lab("too-young", "2021-07-01")

    # Same-day observation must not qualify.
    patient("same-day")
    diagnosis("same-day")
    drug("same-day")
    lab("same-day", "2020-06-15T23:59:59Z")

    # Exactly 5.7 does not satisfy the strict > 5.7 condition.
    patient("exact-threshold")
    diagnosis("exact-threshold")
    drug("exact-threshold")
    lab("exact-threshold", value="5.7")

    # Observation before first metformin prescription.
    patient("before")
    diagnosis("before")
    drug("before")
    lab("before", "2020-06-14")

    # Patient without metformin prescription.
    patient("no-drug")
    diagnosis("no-drug")
    lab("no-drug")

    # Bad inputs used to test validation and quarantine.
    lab("qualifier-0", unit="mg/dL")
    lab("qualifier-1", date="2020-02-30T00:00:00Z")
    lab("missing-patient")
    lab("qualifier-2", value="NaN")

    # Exact duplicate observation.
    rows["observations"].append(
        rows["observations"][0].copy()
    )

    # Valid catalogued non-LOINC outcome code.
    lab("qualifier-0", "2020-07-01", "1.2", "a", "QALY")

    # Valid conversion: 3 g/dL becomes 30 g/L.
    lab("qualifier-0", "2020-07-01", "3", "g/dL", "10834-0")

    # Ambiguous eGFR unit must be rejected.
    lab("qualifier-0", "2020-07-01", "90", "mL/min", "33914-3")

    # Write all four synthetic CSV files.
    for k, rr in rows.items():
        with (root / f"{k}.csv").open(
            "w", newline="", encoding="utf-8"
        ) as f:

            writer = csv.DictWriter(f, fieldnames=headers[k])
            writer.writeheader()
            writer.writerows(rr)


class TestPipeline(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        """Build a temporary database for automated testing."""

        cls.tmp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.tmp.name)

        write_fixture(cls.root)

        cls.db = cls.root / "out.sqlite"
        cls.key = cls.root / "secret.key"

        cls.stats = build(cls.root, cls.db, cls.key)

    @classmethod
    def tearDownClass(cls):
        """Delete temporary files after all connections are closed."""

        cls.tmp.cleanup()

    def test_research_question_boundaries_and_distinct_patients(self):
        """Only the 12 qualifying synthetic patients should be counted."""

        self.assertEqual(
            count(self.db, RESEARCH_QUERY)["count"],
            12
        )

    def test_hosted_filters(self):
        from io import BytesIO
        from clinivault.hosted import create_app
        app = create_app(self.db, "demo.onrender.com")

        def request(path, query=None, origin="https://demo.onrender.com"):
            body = json.dumps(query).encode()
            env = {"PATH_INFO": path, "REQUEST_METHOD": "GET" if query is None else "POST",
                   "HTTP_ORIGIN": origin, "CONTENT_TYPE": "application/json",
                   "CONTENT_LENGTH": str(len(body)), "wsgi.input": BytesIO(body)}
            status = []
            data = b"".join(app(env, lambda code, headers: status.append(code)))
            return int(status[0][:3]), data

        self.assertIn(b"Clear filters", request("/")[1])
        self.assertEqual(request("/api/health")[0], 200)
        self.assertEqual(request("/outputs/render.sqlite")[0], 404)
        path = "/api/cohort"
        self.assertEqual(json.loads(request(path, RESEARCH_QUERY)[1])["count"], 12)
        small = json.loads(request(path, dict(RESEARCH_QUERY, min_age=125))[1])
        self.assertEqual(small["status"], "suppressed")
        self.assertNotIn("count", small)
        self.assertEqual(request(path, {"sql": "invalid"})[0], 400)
        self.assertEqual(request(path, RESEARCH_QUERY, "https://example.org")[0], 403)

    def test_dates_as_written_and_birthday(self):
        """Verify calendar dates, exact age and invalid-date handling."""

        self.assertEqual(
            day("2020-06-16T00:01:00+05:30"),
            "2020-06-16"
        )

        self.assertEqual(age_on("2002-06-16", "2020-06-15"), 17)
        self.assertEqual(age_on("2002-06-15", "2020-06-15"), 18)

        with self.assertRaises(BadRow):
            day("2020-02-30")

    def test_wrong_unit_is_quarantined_including_ambiguous_egfr(self):
        """Wrong HbA1c and ambiguous eGFR units must be rejected."""

        self.assertEqual(
            self.stats["observations"]["rules"]["wrong_lab_unit"],
            2
        )

    def test_impossible_date_and_orphan_and_nonfinite(self):
        """Each intentionally invalid observation must be rejected."""

        for reason in (
            "invalid_date",
            "unknown_patient",
            "invalid_numeric_value"
        ):
            self.assertEqual(
                self.stats["observations"]["rules"][reason],
                1
            )

    def test_duplicate_audited_and_reconciled(self):
        """Check duplicate detection, audit logs and row reconciliation."""

        self.assertEqual(
            self.stats["observations"]["duplicates"],
            1
        )

        # closing() explicitly releases the SQLite connection on Windows.
        with closing(sqlite3.connect(self.db)) as con:

            audit = con.execute(
                "SELECT COUNT(*) FROM audit_log"
            ).fetchone()[0]

            self.assertEqual(
                audit,
                sum(
                    x["rejected"] + x["duplicates"]
                    for x in self.stats.values()
                )
            )

            self.assertIsNone(
                con.execute("PRAGMA foreign_key_check").fetchone()
            )

        # Every input row must be accounted for.
        for s in self.stats.values():
            self.assertEqual(
                s["input_rows"],
                s["accepted"] + s["rejected"] + s["duplicates"]
            )

    def test_catalogued_non_loinc_outcome_is_kept(self):
        """QALY is a valid catalogued clinical outcome."""

        with closing(sqlite3.connect(self.db)) as con:

            result = con.execute(
                """
                SELECT numeric_value, unit
                FROM observations
                WHERE code = 'QALY'
                """
            ).fetchone()

            self.assertEqual(result, (1.2, "a"))

    def test_supported_unit_conversion(self):
        """Check that globulin is converted into its canonical unit."""

        with closing(sqlite3.connect(self.db)) as con:

            result = con.execute(
                """
                SELECT numeric_value, unit
                FROM observations
                WHERE code = '10834-0'
                """
            ).fetchone()

            self.assertEqual(result, (30.0, "g/L"))

    def test_identifiers_tokenized_stable_and_joinable(self):
        """Check privacy, table relationships and stable pseudonyms."""

        key = self.key.read_bytes()
        pid = token(key, "patient", "qualifier-0")

        with closing(sqlite3.connect(self.db)) as con:

            self.assertEqual(
                con.execute(
                    "SELECT COUNT(*) FROM patients WHERE patient_id = ?",
                    (pid,)
                ).fetchone()[0],
                1
            )

            self.assertGreater(
                con.execute(
                    "SELECT COUNT(*) FROM observations WHERE patient_id = ?",
                    (pid,)
                ).fetchone()[0],
                0
            )

            raw = con.execute(
                """
                SELECT patient_id, name_id, address_id,
                       ssn_id, drivers_id, passport_id
                FROM patients
                WHERE patient_id = ?
                """,
                (pid,)
            ).fetchone()

            # Each pseudonym contains 32 hexadecimal characters.
            self.assertTrue(
                all(len(x) == 32 for x in raw)
            )

        # Check that original direct identifiers are not stored
        # inside the generated database file.
        blob = self.db.read_bytes()

        for raw in (
            "qualifier-0",
            "Invented",
            "Synthetic Lane",
            "not-a-real-ssn",
            "fake-driver",
            "fake-passport",
            "missing-patient"
        ):
            self.assertNotIn(raw.encode(), blob)

        # Rebuild using the same secret key.
        second_db = self.root / "second.sqlite"

        build(self.root, second_db, self.key)

        # IMPORTANT:
        # Open second_db, not self.db, to verify pseudonym stability
        # across independently generated databases.
        with closing(sqlite3.connect(second_db)) as con:

            self.assertEqual(
                con.execute(
                    "SELECT COUNT(*) FROM patients WHERE patient_id = ?",
                    (pid,)
                ).fetchone()[0],
                1
            )

    def test_patient_level_query_and_sql_injection_rejected(self):
        """Disallow patient-level filtering and malicious SQL input."""

        for query in (
            {"patient_id": "qualifier-0"},
            {"diagnosis": "44054006 OR 1=1"},
            {
                "lab_code": "4548-4",
                "operator": "OR",
                "value": 1
            }
        ):
            with self.assertRaises(QueryError):
                count(self.db, query)

    def test_small_counts_including_zero_are_suppressed(self):
        """Cohorts below the privacy threshold must not reveal counts."""

        for q in (
            {"lab_code": "10834-0"},
            {"diagnosis": "99999999"}
        ):
            ans = count(self.db, q)

            self.assertEqual(ans["status"], "suppressed")
            self.assertNotIn("count", ans)

    def test_shift_preserves_age_and_all_date_intervals(self):
        shifted = self.root / "shift.sqlite"
        stats = build(self.root, shifted, self.key, shift_dates=True)
        self.assertEqual(count(shifted, RESEARCH_QUERY), count(self.db, RESEARCH_QUERY))
        self.assertEqual(normalized_profile(shifted)["research_result"]["count"], 12)
        with closing(sqlite3.connect(self.db)) as orig, closing(sqlite3.connect(shifted)) as new:
            offsets = {}
            for table, fields in (("patients", "birth_date,death_date"),
                                  ("conditions", "start_date,stop_date"),
                                  ("medications", "start_date,stop_date"),
                                  ("observations", "test_date")):
                self.assertEqual(stats[table]["rules"]["dates_shifted"], stats[table]["accepted"])
                sql = f"SELECT patient_id,{fields} FROM {table} ORDER BY patient_id,2"
                for before, after in zip(orig.execute(sql), new.execute(sql), strict=True):
                    self.assertEqual(before[0], after[0])
                    for a, b in zip(before[1:], after[1:]):
                        if not a:
                            self.assertEqual(b, "")
                            continue
                        delta = (date.fromisoformat(b) - date.fromisoformat(a)).days
                        self.assertTrue(1 <= abs(delta) <= 180)
                        self.assertEqual(offsets.setdefault(before[0], delta), delta)

    def test_blank_and_ragged_records_are_audited(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            write_fixture(root)
            with (root / "conditions.csv").open("a", newline="") as f:
                f.write("\nshort,row\n")
            stats = build(root, root / "db", root / "key")
            self.assertEqual(stats["conditions"]["rules"]["malformed_csv_row"], 2)
            self.assertEqual(raw_profile(root)["conditions"]["malformed_rows"], 2)

    def test_failed_rebuild_keeps_published_database(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            write_fixture(root)
            (root / "observations.csv").write_text("wrong,header\n")
            with self.assertRaises(ValueError):
                build(root, self.db, self.key)
            self.assertEqual(count(self.db, RESEARCH_QUERY)["count"], 12)
            self.assertFalse(Path(str(self.db) + ".building").exists())

    def test_small_database_dashboard_withholds_patient_total(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            write_fixture(root)
            path = root / "patients.csv"
            with path.open(newline="") as f:
                rows = list(csv.reader(f))
            with path.open("w", newline="") as f:
                csv.writer(f).writerows(rows[:10])
            db = root / "small.sqlite"
            self.assertEqual(build(root, db, root / "key")["patients"]["accepted"], 9)
            report = dashboard_profile(db)
            self.assertEqual(report["quality"], {})
            self.assertEqual(report["audit"], [])
            self.assertEqual(report["coverage"], [])
            self.assertEqual(report["research_result"]["status"], "suppressed")

    def test_catalog_and_output_validation(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            catalog = root / "catalog.json"
            catalog.write_text('{"123": {"type": "numeric"}}')
            with self.assertRaisesRegex(ValueError, "Each lab"):
                build(self.root, root / "db", self.key, unit_catalog=catalog)
            with self.assertRaisesRegex(ValueError, "Database path"):
                build(self.root, self.key, self.key)
            with self.assertRaisesRegex(ValueError, "Database path"):
                build(self.root, self.root / "patients.csv", self.key)

    def test_api_endpoints(self):
        """Test the HTTP server using a temporary local port."""

        # Port 0 allows the operating system to select an available port.
        server = ThreadingHTTPServer(
            ("127.0.0.1", 0),
            make_handler(self.db)
        )

        thread = threading.Thread(
            target=server.serve_forever,
            daemon=True
        )

        thread.start()

        base = f"http://127.0.0.1:{server.server_port}"

        def post(q):
            req = urllib.request.Request(
                base + "/api/cohort",
                json.dumps(q).encode(),
                {"Content-Type": "application/json"}
            )

            with urllib.request.urlopen(req, timeout=5) as res:
                return json.load(res)

        try:
            # Verify the research query endpoint.
            self.assertEqual(
                post(RESEARCH_QUERY)["count"],
                12
            )

            # Verify small-cohort suppression.
            self.assertEqual(
                post({"lab_code": "10834-0"})["status"],
                "suppressed"
            )

            with urllib.request.urlopen(
                base + "/api/research",
                timeout=5
            ) as r:

                self.assertEqual(
                    json.load(r)["count"],
                    12
                )

            # Verify the dashboard is served.
            with urllib.request.urlopen(
                base + "/",
                timeout=5
            ) as r:

                self.assertIn(b"CliniVault", r.read())

            # Patient-level filtering must return HTTP 400.
            with self.assertRaises(urllib.error.HTTPError) as e:
                post({"patient_id": "qualifier-0"})

            try:
                self.assertEqual(e.exception.code, 400)
            finally:
                e.exception.close()

        finally:
            # Release server resources even if a test fails.
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)


if __name__ == "__main__":
    unittest.main()