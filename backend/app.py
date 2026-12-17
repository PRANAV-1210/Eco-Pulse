"""Flask application entrypoint and API routes for EcoPulse.

OWNER: Yash - Flask + SQLite.
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import uuid

from flask import Flask, jsonify, render_template, request

from analysis.engine import reconstruct_incident
from backend.db import (
    VALID_CATEGORIES,
    VALID_SYMPTOMS,
    init_db,
    insert_report,
    insert_reports,
    list_reports,
)

BASE_DIR = Path(__file__).resolve().parent.parent

# Synthetic placeholder reports used only when analysis.demo_data does not exist.
SYNTHETIC_PLACEHOLDER_REPORTS: list[dict] = [
    {
        "id": "synth-001",
        "reporter_id": "citizen-synth-1",
        "lat": 12.9716,
        "lon": 77.5946,
        "timestamp": "2026-12-17T08:15:00Z",
        "category": "water_pollution",
        "symptom": "foam",
        "severity": 4,
        "description": "[Synthetic demo] Suspected white foam observed along canal bend.",
        "has_photo": True,
    },
    {
        "id": "synth-002",
        "reporter_id": "citizen-synth-2",
        "lat": 12.9732,
        "lon": 77.5968,
        "timestamp": "2026-12-17T08:45:00Z",
        "category": "water_pollution",
        "symptom": "foul_odor",
        "severity": 3,
        "description": "[Synthetic demo] Suspected chemical odor reported downstream of bridge.",
        "has_photo": False,
    },
    {
        "id": "synth-003",
        "reporter_id": "citizen-synth-3",
        "lat": 12.9750,
        "lon": 77.5990,
        "timestamp": "2026-12-17T09:10:00Z",
        "category": "wildlife_death",
        "symptom": "fish_death",
        "severity": 5,
        "description": "[Synthetic demo] Suspected fish mortality near outlet channel.",
        "has_photo": True,
    },
]

app = Flask(
    __name__,
    template_folder=str(BASE_DIR / "frontend" / "templates"),
    static_folder=str(BASE_DIR / "frontend" / "static"),
)


def _normalize_incoming_report(payload: dict) -> tuple[dict | None, str | None]:
    """Validate and normalize an incoming JSON payload to the REPORT contract."""
    if not isinstance(payload, dict):
        return None, "Request body must be a JSON object."

    try:
        lat = float(payload["lat"])
        lon = float(payload["lon"])
    except (KeyError, TypeError, ValueError):
        return None, "Valid numeric 'lat' and 'lon' fields are required."

    category = str(payload.get("category", "")).strip()
    if category not in VALID_CATEGORIES:
        return None, f"Invalid 'category'. Allowed: {sorted(VALID_CATEGORIES)}."

    symptom = str(payload.get("symptom", "")).strip()
    if symptom not in VALID_SYMPTOMS:
        return None, f"Invalid 'symptom'. Allowed: {sorted(VALID_SYMPTOMS)}."

    raw_severity = payload.get("severity")
    if raw_severity is None or raw_severity == "":
        severity = None
    else:
        try:
            severity = int(raw_severity)
        except (TypeError, ValueError):
            return None, "'severity' must be an integer between 1 and 5 or null."
        if severity < 1 or severity > 5:
            return None, "'severity' must be between 1 and 5."

    timestamp = str(
        payload.get("timestamp")
        or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    ).strip()

    report = {
        "id": str(payload.get("id") or f"rep-{uuid.uuid4().hex[:8]}"),
        "reporter_id": str(payload.get("reporter_id") or "citizen-anon"),
        "lat": lat,
        "lon": lon,
        "timestamp": timestamp,
        "category": category,
        "symptom": symptom,
        "severity": severity,
        "description": str(payload.get("description") or "").strip(),
        "has_photo": bool(payload.get("has_photo", False)),
    }
    return report, None


@app.get("/")
def index():
    """Serve the citizen report form and map."""
    return render_template("index.html")


@app.get("/desk")
def desk():
    """Serve the investigator desk."""
    return render_template("desk.html")


@app.get("/api/reports")
def api_get_reports():
    """Return all stored reports."""
    return jsonify(list_reports())


@app.post("/api/reports")
def api_create_report():
    """Validate and store a citizen report."""
    payload = request.get_json(silent=True)
    report, error = _normalize_incoming_report(payload)
    if error or report is None:
        return jsonify({"error": error}), 400
    stored = insert_report(report)
    return jsonify(stored), 201


@app.post("/api/demo/seed")
def api_seed_demo():
    """Load synthetic demo reports from analysis.demo_data or fallback placeholders."""
    try:
        from analysis.demo_data import DEMO_REPORTS  # type: ignore import-not-found

        demo_reports = list(DEMO_REPORTS)
    except ImportError:
        demo_reports = list(SYNTHETIC_PLACEHOLDER_REPORTS)

    stored = insert_reports(demo_reports)
    return jsonify({"seeded": len(stored), "synthetic": True, "reports": stored}), 201


@app.post("/api/reconstruct")
def api_reconstruct():
    """Run incident reconstruction on all stored reports and return ENGINE RESULT."""
    reports = list_reports()
    result = reconstruct_incident(reports)
    return jsonify(result)


@app.get("/api/waterway")
def api_waterway():
    """Return configured demo waterway nodes or an empty list."""
    try:
        from analysis.waterway import NODES  # type: ignore import-not-found

        nodes = list(NODES)
    except ImportError:
        nodes = []
    return jsonify(nodes)


init_db()

if __name__ == "__main__":
    init_db()
    app.run(host="127.0.0.1", port=5000, debug=False)
