"""Flask application entrypoint and API routes for EcoPulse.

OWNER: Yash - Flask + SQLite.
"""

from __future__ import annotations

from datetime import datetime, timezone
import math
from pathlib import Path
import sqlite3
import sys
import uuid

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from flask import Flask, Response, jsonify, render_template, request
from jinja2 import TemplateNotFound

from backend.db import (
    VALID_CATEGORIES,
    VALID_SYMPTOMS,
    delete_all_reports,
    get_all_reports,
    get_report,
    init_db,
    insert_report,
    insert_reports,
)
from backend.demo_fallback import FALLBACK_DEMO_REPORTS
from backend.engine_adapter import is_mock_result, run_reconstruction

app = Flask(
    __name__,
    template_folder=str(BASE_DIR / "frontend" / "templates"),
    static_folder=str(BASE_DIR / "frontend" / "static"),
)


def _db_path():
    """Return optional test DB path override from Flask app config."""
    return app.config.get("DB_PATH")


def _validate_coordinate(value: object, name: str, min_val: float, max_val: float, details: list[str]) -> float | None:
    """Validate a finite numeric coordinate (rejecting booleans and out-of-range values)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        details.append(f"'{name}' must be a number between {min_val} and {max_val}.")
        return None
    numeric = float(value)
    if not math.isfinite(numeric) or numeric < min_val or numeric > max_val:
        details.append(f"'{name}' must be between {min_val} and {max_val}.")
        return None
    return numeric


def _validate_incoming_report(payload: object) -> tuple[dict | None, list[str]]:
    """Validate and normalize an incoming JSON payload to the REPORT contract."""
    if not isinstance(payload, dict):
        return None, ["Request body must be a JSON object."]

    details: list[str] = []

    raw_reporter_id = payload.get("reporter_id")
    if not isinstance(raw_reporter_id, str) or not raw_reporter_id.strip():
        details.append("'reporter_id' is required and must be a non-empty string.")
        reporter_id = ""
    else:
        reporter_id = raw_reporter_id.strip()

    if "lat" not in payload:
        details.append("'lat' is required.")
        lat = None
    else:
        lat = _validate_coordinate(payload["lat"], "lat", -90.0, 90.0, details)

    if "lon" not in payload:
        details.append("'lon' is required.")
        lon = None
    else:
        lon = _validate_coordinate(payload["lon"], "lon", -180.0, 180.0, details)

    raw_category = payload.get("category")
    if not isinstance(raw_category, str) or raw_category not in VALID_CATEGORIES:
        details.append(f"'category' must be one of: {', '.join(sorted(VALID_CATEGORIES))}.")
        category = ""
    else:
        category = raw_category

    raw_symptom = payload.get("symptom")
    if not isinstance(raw_symptom, str) or raw_symptom not in VALID_SYMPTOMS:
        details.append(f"'symptom' must be one of: {', '.join(sorted(VALID_SYMPTOMS))}.")
        symptom = ""
    else:
        symptom = raw_symptom

    raw_description = payload.get("description")
    if not isinstance(raw_description, str) or not raw_description.strip():
        details.append("'description' is required and must be a non-empty string.")
        description = ""
    else:
        description = raw_description.strip()

    if "id" in payload and payload["id"] is not None:
        raw_id = payload["id"]
        if not isinstance(raw_id, str) or not raw_id.strip():
            details.append("'id' must be a non-empty string when provided.")
            report_id = ""
        else:
            report_id = raw_id.strip()
    else:
        report_id = f"rep-{uuid.uuid4().hex[:8]}"

    if "timestamp" in payload and payload["timestamp"] is not None:
        raw_ts = payload["timestamp"]
        if not isinstance(raw_ts, str) or not raw_ts.strip():
            details.append("'timestamp' must be a valid ISO-8601 datetime string.")
            timestamp = ""
        else:
            ts_candidate = raw_ts.strip()
            if not any(sep in ts_candidate for sep in ("T", "t", " ")):
                details.append("'timestamp' must be a full ISO-8601 datetime, not date-only.")
                timestamp = ""
            else:
                try:
                    parsed = datetime.fromisoformat(ts_candidate)
                except ValueError:
                    details.append("'timestamp' must be a parseable ISO-8601 datetime string.")
                    timestamp = ""
                else:
                    if parsed.tzinfo is None:
                        parsed = parsed.replace(tzinfo=timezone.utc)
                    else:
                        parsed = parsed.astimezone(timezone.utc)
                    timestamp = parsed.strftime("%Y-%m-%dT%H:%M:%SZ")
    else:
        timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    raw_severity = payload.get("severity")
    if "severity" not in payload or raw_severity is None:
        severity = None
    elif isinstance(raw_severity, bool) or not isinstance(raw_severity, int) or raw_severity < 1 or raw_severity > 5:
        details.append("'severity' must be an integer between 1 and 5 or null.")
        severity = None
    else:
        severity = raw_severity

    if "has_photo" not in payload:
        has_photo = False
    elif not isinstance(payload["has_photo"], bool):
        details.append("'has_photo' must be a boolean.")
        has_photo = False
    else:
        has_photo = payload["has_photo"]

    if details:
        return None, details

    return (
        {
            "id": report_id,
            "reporter_id": reporter_id,
            "lat": lat,
            "lon": lon,
            "timestamp": timestamp,
            "category": category,
            "symptom": symptom,
            "severity": severity,
            "description": description,
            "has_photo": has_photo,
        },
        [],
    )


def _render_or_placeholder(template_name: str, placeholder: str):
    """Render an HTML template if present, otherwise return a plain-text placeholder."""
    try:
        return render_template(template_name)
    except TemplateNotFound:
        return Response(placeholder, status=200, mimetype="text/plain")


@app.get("/")
def index():
    """Serve the citizen report form and map."""
    return _render_or_placeholder("index.html", "EcoPulse citizen report page")


@app.get("/desk")
def desk():
    """Serve the investigator desk."""
    return _render_or_placeholder("desk.html", "EcoPulse investigator desk")


@app.get("/api/reports")
def api_get_reports():
    """Return all stored reports."""
    return jsonify(get_all_reports(db_path=_db_path())), 200


# Extra route not in docs/api_contract.md: fetch a single report by id.
@app.get("/api/reports/<report_id>")
def api_get_report(report_id: str):
    """Return a single stored report by id, or 404 if not found."""
    report = get_report(report_id, db_path=_db_path())
    if report is None:
        return jsonify({"error": "report not found"}), 404
    return jsonify(report), 200


@app.post("/api/reports")
def api_create_report():
    """Validate and store a citizen report."""
    payload = request.get_json(silent=True)
    report, details = _validate_incoming_report(payload)
    if details or report is None:
        return jsonify({"error": "validation failed", "details": details}), 400
    try:
        stored = insert_report(report, db_path=_db_path())
    except sqlite3.IntegrityError:
        return (
            jsonify(
                {
                    "error": "duplicate report id",
                    "details": [f"Report with id '{report['id']}' already exists."],
                }
            ),
            409,
        )
    return jsonify(stored), 201


@app.post("/api/demo/seed")
def api_seed_demo():
    """Load synthetic demo reports from analysis.demo_data or fallback list."""
    demo_reports: list[dict] = []
    try:
        from analysis.demo_data import DEMO_REPORTS  # type: ignore import-not-found

        if DEMO_REPORTS:
            demo_reports = list(DEMO_REPORTS)
    except ImportError:
        demo_reports = []

    if not demo_reports:
        demo_reports = list(FALLBACK_DEMO_REPORTS)

    stored = insert_reports(demo_reports, db_path=_db_path())
    return jsonify({"seeded": len(stored), "synthetic": True, "reports": stored}), 201


# extra route, not in docs/api_contract.md
@app.post("/api/demo/reset")
def api_reset_demo():
    """Delete all stored reports and return the deleted count."""
    deleted = delete_all_reports(db_path=_db_path())
    return jsonify({"deleted": deleted, "synthetic": True}), 200


@app.post("/api/reconstruct")
def api_reconstruct():
    """Run incident reconstruction on all stored reports and return ENGINE RESULT."""
    reports = get_all_reports(db_path=_db_path())
    result = run_reconstruction(reports)
    resp = jsonify(result)
    resp.headers["X-Engine"] = "mock" if is_mock_result(result) else "real"
    return resp, 200


@app.get("/api/waterway")
def api_waterway():
    """Return configured demo waterway nodes as full objects, or an empty list."""
    try:
        from analysis.waterway import NODES  # type: ignore import-not-found
    except Exception:
        return jsonify([]), 200

    if isinstance(NODES, dict):
        nodes = [
            {
                "id": str(node_id),
                "node_id": str(node_id),
                **(dict(node_data) if isinstance(node_data, dict) else {}),
            }
            for node_id, node_data in NODES.items()
        ]
    elif isinstance(NODES, (list, tuple)):
        nodes = []
        for idx, item in enumerate(NODES):
            if isinstance(item, dict):
                node_copy = dict(item)
                node_key = node_copy.get("node_id") or node_copy.get("id") or f"node-{idx + 1}"
                node_copy.setdefault("id", str(node_key))
                node_copy.setdefault("node_id", str(node_key))
                nodes.append(node_copy)
    else:
        nodes = []

    return jsonify(nodes), 200


init_db()

if __name__ == "__main__":
    init_db()
    app.run(host="0.0.0.0", port=5000, debug=False)
