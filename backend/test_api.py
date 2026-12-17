"""Unit tests for the EcoPulse Flask report API and SQLite persistence."""

from __future__ import annotations

import os
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

# Ensure importing backend.app never creates or touches backend/ecopulse.db.
_IMPORT_TEMP_DIR = tempfile.TemporaryDirectory()
_ORIGINAL_DB_ENV = os.environ.get("ECOPULSE_DB_PATH")
os.environ["ECOPULSE_DB_PATH"] = str(Path(_IMPORT_TEMP_DIR.name) / "import_init.db")

from backend.app import _validate_incoming_report, app  # noqa: E402
from backend.db import count_reports, init_db, insert_reports  # noqa: E402
from backend.demo_fallback import FALLBACK_DEMO_REPORTS  # noqa: E402
from backend.engine_adapter import MOCK_WARNING  # noqa: E402

CONTRACT_REPORT_KEYS = {
    "id",
    "reporter_id",
    "lat",
    "lon",
    "timestamp",
    "category",
    "symptom",
    "severity",
    "description",
    "has_photo",
}

ENGINE_RESULT_KEYS = {
    "engine_version",
    "assumptions",
    "report_assessments",
    "clusters",
    "unclustered",
    "candidates",
    "priority",
    "exposure",
    "warnings",
}


def tearDownModule() -> None:
    """Restore environment and remove temporary import directory."""
    if _ORIGINAL_DB_ENV is None:
        os.environ.pop("ECOPULSE_DB_PATH", None)
    else:
        os.environ["ECOPULSE_DB_PATH"] = _ORIGINAL_DB_ENV
    _IMPORT_TEMP_DIR.cleanup()


class ReportApiTestCase(unittest.TestCase):
    """Tests for /api/reports endpoints using an isolated temporary SQLite DB."""

    def setUp(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory()
        self.db_path = Path(self._tmpdir.name) / "test_ecopulse.db"
        app.config["TESTING"] = True
        app.config["DB_PATH"] = str(self.db_path)
        init_db(self.db_path)
        self.client = app.test_client()

    def tearDown(self) -> None:
        app.config.pop("DB_PATH", None)
        self._tmpdir.cleanup()

    @staticmethod
    def _valid_payload(**overrides) -> dict:
        payload = {
            "reporter_id": "citizen-test-01",
            "lat": 12.9716,
            "lon": 77.5946,
            "category": "water_pollution",
            "symptom": "foam",
            "severity": 4,
            "description": "Synthetic test report: suspected foam near outfall.",
            "has_photo": True,
        }
        payload.update(overrides)
        return payload

    def test_valid_post_returns_201_and_exact_contract_keys(self) -> None:
        res = self.client.post("/api/reports", json=self._valid_payload())
        self.assertEqual(res.status_code, 201)
        data = res.get_json()
        self.assertIsInstance(data, dict)
        self.assertEqual(set(data.keys()), CONTRACT_REPORT_KEYS)
        self.assertTrue(data["id"].startswith("rep-"))
        self.assertEqual(len(data["id"]), 12)
        self.assertTrue(data["timestamp"].endswith("Z"))
        self.assertIsInstance(data["has_photo"], bool)
        self.assertTrue(data["has_photo"])
        self.assertEqual(count_reports(self.db_path), 1)

    def test_get_reports_list_ordered_by_timestamp_then_id(self) -> None:
        self.client.post(
            "/api/reports",
            json=self._valid_payload(id="rep-b", timestamp="2026-12-17T10:00:00Z"),
        )
        self.client.post(
            "/api/reports",
            json=self._valid_payload(id="rep-a", timestamp="2026-12-17T10:00:00Z"),
        )
        self.client.post(
            "/api/reports",
            json=self._valid_payload(id="rep-early", timestamp="2026-12-17T09:00:00Z"),
        )

        res = self.client.get("/api/reports")
        self.assertEqual(res.status_code, 200)
        items = res.get_json()
        self.assertIsInstance(items, list)
        self.assertEqual([item["id"] for item in items], ["rep-early", "rep-a", "rep-b"])

    def test_get_report_by_id(self) -> None:
        created = self.client.post(
            "/api/reports",
            json=self._valid_payload(id="rep-lookup01"),
        ).get_json()

        res = self.client.get("/api/reports/rep-lookup01")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.get_json(), created)

    def test_get_unknown_report_returns_404(self) -> None:
        res = self.client.get("/api/reports/rep-does-not-exist")
        self.assertEqual(res.status_code, 404)
        self.assertEqual(res.get_json(), {"error": "report not found"})

    def test_missing_required_field_returns_400(self) -> None:
        payload = self._valid_payload()
        del payload["description"]
        res = self.client.post("/api/reports", json=payload)
        self.assertEqual(res.status_code, 400)
        body = res.get_json()
        self.assertEqual(body["error"], "validation failed")
        self.assertTrue(any("description" in msg for msg in body["details"]))

    def test_bad_category_returns_400(self) -> None:
        res = self.client.post(
            "/api/reports",
            json=self._valid_payload(category="noise_pollution"),
        )
        self.assertEqual(res.status_code, 400)
        body = res.get_json()
        self.assertEqual(body["error"], "validation failed")
        self.assertTrue(any("category" in msg for msg in body["details"]))

    def test_severity_9_returns_400(self) -> None:
        res = self.client.post(
            "/api/reports",
            json=self._valid_payload(severity=9),
        )
        self.assertEqual(res.status_code, 400)
        body = res.get_json()
        self.assertEqual(body["error"], "validation failed")
        self.assertTrue(any("severity" in msg for msg in body["details"]))

    def test_lat_out_of_range_returns_400(self) -> None:
        res = self.client.post(
            "/api/reports",
            json=self._valid_payload(lat=95.0),
        )
        self.assertEqual(res.status_code, 400)
        body = res.get_json()
        self.assertEqual(body["error"], "validation failed")
        self.assertTrue(any("lat" in msg for msg in body["details"]))

    def test_boolean_lat_returns_400(self) -> None:
        res = self.client.post(
            "/api/reports",
            json=self._valid_payload(lat=True),
        )
        self.assertEqual(res.status_code, 400)
        body = res.get_json()
        self.assertEqual(body["error"], "validation failed")

    def test_severity_null_is_accepted(self) -> None:
        res = self.client.post(
            "/api/reports",
            json=self._valid_payload(severity=None),
        )
        self.assertEqual(res.status_code, 201)
        data = res.get_json()
        self.assertIsNone(data["severity"])

        fetched = self.client.get(f"/api/reports/{data['id']}").get_json()
        self.assertIsNone(fetched["severity"])

    def test_duplicate_id_returns_409(self) -> None:
        payload = self._valid_payload(id="rep-dup0001")
        first = self.client.post("/api/reports", json=payload)
        self.assertEqual(first.status_code, 201)

        second = self.client.post("/api/reports", json=payload)
        self.assertEqual(second.status_code, 409)
        self.assertEqual(count_reports(self.db_path), 1)

    def test_non_json_body_returns_400(self) -> None:
        res = self.client.post(
            "/api/reports",
            data="not json",
            content_type="text/plain",
        )
        self.assertEqual(res.status_code, 400)
        body = res.get_json()
        self.assertEqual(body["error"], "validation failed")

    def test_pages_return_200(self) -> None:
        self.assertEqual(self.client.get("/").status_code, 200)
        self.assertEqual(self.client.get("/desk").status_code, 200)

    def test_timestamp_offset_converted_to_utc(self) -> None:
        res = self.client.post(
            "/api/reports",
            json=self._valid_payload(timestamp="2026-12-17T16:00:00+05:30"),
        )
        self.assertEqual(res.status_code, 201)
        self.assertEqual(res.get_json()["timestamp"], "2026-12-17T10:30:00Z")

    def test_timestamp_naive_assumed_utc(self) -> None:
        res = self.client.post(
            "/api/reports",
            json=self._valid_payload(timestamp="2026-12-17T10:30:00"),
        )
        self.assertEqual(res.status_code, 201)
        self.assertEqual(res.get_json()["timestamp"], "2026-12-17T10:30:00Z")

    def test_timestamp_date_only_returns_400(self) -> None:
        res = self.client.post(
            "/api/reports",
            json=self._valid_payload(timestamp="2026-12-17"),
        )
        self.assertEqual(res.status_code, 400)
        body = res.get_json()
        self.assertEqual(body["error"], "validation failed")
        self.assertTrue(any("timestamp" in msg for msg in body["details"]))

    def test_timestamp_z_input_unchanged(self) -> None:
        res = self.client.post(
            "/api/reports",
            json=self._valid_payload(timestamp="2026-12-17T10:30:00Z"),
        )
        self.assertEqual(res.status_code, 201)
        self.assertEqual(res.get_json()["timestamp"], "2026-12-17T10:30:00Z")

    def test_fallback_demo_reports_all_valid(self) -> None:
        self.assertEqual(len(FALLBACK_DEMO_REPORTS), 18)
        expected_ids = [f"demo-{idx:03d}" for idx in range(1, 19)]
        self.assertEqual([r["id"] for r in FALLBACK_DEMO_REPORTS], expected_ids)

        for item in FALLBACK_DEMO_REPORTS:
            self.assertEqual(set(item.keys()), CONTRACT_REPORT_KEYS)
            self.assertIn("[synthetic]", item["description"].lower())
            normalized, details = _validate_incoming_report(item)
            self.assertEqual(details, [], f"Validation failed for {item['id']}: {details}")
            self.assertIsNotNone(normalized)
            res = self.client.post("/api/reports", json=item)
            self.assertEqual(res.status_code, 201, f"POST failed for {item['id']}: {res.get_json()}")

        self.assertEqual(count_reports(self.db_path), 18)

    def test_seed_demo_twice_is_idempotent(self) -> None:
        first = self.client.post("/api/demo/seed")
        self.assertEqual(first.status_code, 201)
        first_body = first.get_json()
        self.assertTrue(first_body["synthetic"])
        expected_count = first_body["seeded"]
        self.assertGreater(expected_count, 0)
        self.assertEqual(len(first_body["reports"]), expected_count)

        second = self.client.post("/api/demo/seed")
        self.assertEqual(second.status_code, 201)
        second_body = second.get_json()
        self.assertEqual(second_body["seeded"], expected_count)

        all_reports = self.client.get("/api/reports").get_json()
        self.assertEqual(len(all_reports), expected_count)
        self.assertEqual(count_reports(self.db_path), expected_count)

    def test_seed_demo_uses_fallback_when_demo_data_empty(self) -> None:
        empty_mod = types.ModuleType("analysis.demo_data")
        empty_mod.DEMO_REPORTS = []
        with patch.dict(sys.modules, {"analysis.demo_data": empty_mod}):
            res = self.client.post("/api/demo/seed")
        self.assertEqual(res.status_code, 201)
        body = res.get_json()
        self.assertEqual(body["seeded"], 18)
        self.assertEqual(count_reports(self.db_path), 18)

    def test_reconstruct_empty_db_returns_200(self) -> None:
        res = self.client.post("/api/reconstruct")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.headers.get("X-Engine"), "real")
        body = res.get_json()
        self.assertEqual(set(body.keys()), ENGINE_RESULT_KEYS)

    def test_reconstruct_mock_fallback_when_engine_fails(self) -> None:
        self.client.post("/api/reports", json=self._valid_payload(id="rep-mock-1"))
        self.client.post("/api/reports", json=self._valid_payload(id="rep-mock-2"))

        broken_engine = types.ModuleType("analysis.engine")

        def _boom(_reports):
            raise RuntimeError("engine crashed")

        broken_engine.reconstruct_incident = _boom
        with patch.dict(sys.modules, {"analysis.engine": broken_engine}):
            res = self.client.post("/api/reconstruct")

        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.headers.get("X-Engine"), "mock")
        body = res.get_json()
        self.assertEqual(set(body.keys()), ENGINE_RESULT_KEYS)
        self.assertEqual(body["engine_version"], "mock-0")
        self.assertEqual(body["priority"]["score"], 0)
        self.assertEqual(body["priority"]["level"], "Low")
        self.assertIn(MOCK_WARNING, body["warnings"])
        self.assertEqual(
            [item["report_id"] for item in body["report_assessments"]],
            ["rep-mock-1", "rep-mock-2"],
        )

    def test_reconstruct_real_path_with_fake_engine_returns_unchanged_dict(self) -> None:
        self.client.post("/api/reports", json=self._valid_payload(id="rep-real-1"))
        known_result = {
            "engine_version": "fake-9.9.9",
            "assumptions": ["Fake test assumption"],
            "report_assessments": [
                {
                    "report_id": "rep-real-1",
                    "quality_score": 95,
                    "flags": [],
                    "duplicate_of": None,
                }
            ],
            "clusters": [],
            "unclustered": [],
            "candidates": [],
            "priority": {"score": 42, "level": "Medium", "factors": []},
            "exposure": {"downstream_node_ids": [], "assumptions": []},
            "warnings": [],
        }
        fake_engine = types.ModuleType("analysis.engine")
        fake_engine.reconstruct_incident = lambda _reports: known_result
        with patch.dict(sys.modules, {"analysis.engine": fake_engine}):
            res = self.client.post("/api/reconstruct")

        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.headers.get("X-Engine"), "real")
        self.assertEqual(res.get_json(), known_result)

    def test_waterway_returns_full_node_objects(self) -> None:
        res = self.client.get("/api/waterway")
        self.assertEqual(res.status_code, 200)
        nodes = res.get_json()
        self.assertIsInstance(nodes, list)
        self.assertGreater(len(nodes), 0)
        for node in nodes:
            self.assertIsInstance(node, dict)
            self.assertIn("id", node)
            self.assertIn("node_id", node)
            self.assertEqual(node["id"], node["node_id"])
            self.assertIsInstance(node["lat"], (int, float))
            self.assertIsInstance(node["lon"], (int, float))
            self.assertIn("name", node)

    def test_waterway_returns_empty_list_when_import_fails(self) -> None:
        with patch.dict(sys.modules, {"analysis.waterway": None}):
            res = self.client.get("/api/waterway")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.get_json(), [])

    def test_reconstruct_mixed_naive_and_z_timestamps_real_engine(self) -> None:
        seed_res = self.client.post("/api/demo/seed")
        self.assertEqual(seed_res.status_code, 201)

        extra = self._valid_payload(
            id="rep-z-mixed",
            reporter_id="u99",
            lat=17.5042,
            lon=78.3135,
            timestamp="2026-12-15T10:30:00Z",
            category="water_pollution",
            symptom="foam",
            severity=4,
            description="[synthetic] Mixed Z-timestamp report near outfall.",
        )
        post_res = self.client.post("/api/reports", json=extra)
        self.assertEqual(post_res.status_code, 201)

        res = self.client.post("/api/reconstruct")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.headers.get("X-Engine"), "real")
        body = res.get_json()
        self.assertEqual(set(body.keys()), ENGINE_RESULT_KEYS)
        self.assertEqual(body["engine_version"], "0.1.0")
        self.assertFalse(any(w.startswith("Engine error:") for w in body["warnings"]))
        self.assertIn("rep-z-mixed", [a["report_id"] for a in body["report_assessments"]])
        self.assertGreater(len(body["clusters"]), 0)
        cluster_ids = body["clusters"][0]["report_ids"]
        self.assertIn("rep-z-mixed", cluster_ids)
        self.assertLess(cluster_ids.index("R003"), cluster_ids.index("rep-z-mixed"))
        self.assertLess(cluster_ids.index("rep-z-mixed"), cluster_ids.index("R004"))

    def test_reconstruct_all_z_timestamps_real_engine(self) -> None:
        insert_reports(FALLBACK_DEMO_REPORTS, db_path=self.db_path)
        res = self.client.post("/api/reconstruct")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.headers.get("X-Engine"), "real")
        body = res.get_json()
        self.assertEqual(set(body.keys()), ENGINE_RESULT_KEYS)
        self.assertEqual(body["engine_version"], "0.1.0")
        self.assertFalse(any(w.startswith("Engine error:") for w in body["warnings"]))
        self.assertEqual(len(body["report_assessments"]), len(FALLBACK_DEMO_REPORTS))

    def test_demo_reset_seed_cycle(self) -> None:
        first_seed = self.client.post("/api/demo/seed")
        self.assertEqual(first_seed.status_code, 201)
        seeded_count = first_seed.get_json()["seeded"]
        self.assertEqual(count_reports(self.db_path), seeded_count)

        reset_res = self.client.post("/api/demo/reset")
        self.assertEqual(reset_res.status_code, 200)
        self.assertEqual(
            reset_res.get_json(),
            {"deleted": seeded_count, "synthetic": True},
        )
        self.assertEqual(count_reports(self.db_path), 0)

        second_seed = self.client.post("/api/demo/seed")
        self.assertEqual(second_seed.status_code, 201)
        self.assertEqual(second_seed.get_json()["seeded"], seeded_count)
        self.assertEqual(count_reports(self.db_path), seeded_count)


if __name__ == "__main__":
    unittest.main()
