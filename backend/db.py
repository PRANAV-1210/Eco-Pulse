"""SQLite persistence helpers for EcoPulse.

OWNER: Yash - Flask + SQLite.
"""

from __future__ import annotations

import os
import sqlite3
from pathlib import Path

DEFAULT_DB_PATH = Path(__file__).resolve().parent.parent / "ecopulse.db"

VALID_CATEGORIES = {
    "water_pollution",
    "illegal_dumping",
    "deforestation",
    "wildlife_death",
    "air_pollution",
}

VALID_SYMPTOMS = {
    "discoloration",
    "foam",
    "fish_death",
    "foul_odor",
    "dumping",
    "smoke",
    "tree_felling",
    "no_visible_issue",
}


def get_db_path() -> Path:
    """Return the configured SQLite database file path."""
    override = os.environ.get("ECOPULSE_DB_PATH")
    return Path(override) if override else DEFAULT_DB_PATH


def get_connection() -> sqlite3.Connection:
    """Open a SQLite connection with row access by column name."""
    conn = sqlite3.connect(get_db_path())
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    """Create the reports table if it does not already exist."""
    with get_connection() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS reports (
                id TEXT PRIMARY KEY,
                reporter_id TEXT NOT NULL,
                lat REAL NOT NULL,
                lon REAL NOT NULL,
                timestamp TEXT NOT NULL,
                category TEXT NOT NULL,
                symptom TEXT NOT NULL,
                severity INTEGER,
                description TEXT NOT NULL,
                has_photo INTEGER NOT NULL DEFAULT 0
            )
            """
        )
        conn.commit()


def _row_to_report(row: sqlite3.Row) -> dict:
    """Convert a SQLite row into a contract-compliant REPORT dict."""
    return {
        "id": str(row["id"]),
        "reporter_id": str(row["reporter_id"]),
        "lat": float(row["lat"]),
        "lon": float(row["lon"]),
        "timestamp": str(row["timestamp"]),
        "category": str(row["category"]),
        "symptom": str(row["symptom"]),
        "severity": int(row["severity"]) if row["severity"] is not None else None,
        "description": str(row["description"]),
        "has_photo": bool(row["has_photo"]),
    }


def list_reports() -> list[dict]:
    """Return all stored reports ordered by timestamp ascending."""
    init_db()
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT id, reporter_id, lat, lon, timestamp, category, symptom,
                   severity, description, has_photo
            FROM reports
            ORDER BY timestamp ASC, id ASC
            """
        ).fetchall()
    return [_row_to_report(row) for row in rows]


def insert_report(report: dict) -> dict:
    """Insert or replace a single REPORT record and return it."""
    init_db()
    with get_connection() as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO reports (
                id, reporter_id, lat, lon, timestamp, category, symptom,
                severity, description, has_photo
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                str(report["id"]),
                str(report["reporter_id"]),
                float(report["lat"]),
                float(report["lon"]),
                str(report["timestamp"]),
                str(report["category"]),
                str(report["symptom"]),
                int(report["severity"]) if report["severity"] is not None else None,
                str(report["description"]),
                1 if report["has_photo"] else 0,
            ),
        )
        conn.commit()
    return {
        "id": str(report["id"]),
        "reporter_id": str(report["reporter_id"]),
        "lat": float(report["lat"]),
        "lon": float(report["lon"]),
        "timestamp": str(report["timestamp"]),
        "category": str(report["category"]),
        "symptom": str(report["symptom"]),
        "severity": int(report["severity"]) if report["severity"] is not None else None,
        "description": str(report["description"]),
        "has_photo": bool(report["has_photo"]),
    }


def insert_reports(reports: list[dict]) -> list[dict]:
    """Insert or replace multiple REPORT records in a single transaction."""
    init_db()
    stored: list[dict] = []
    with get_connection() as conn:
        for report in reports:
            normalized = {
                "id": str(report["id"]),
                "reporter_id": str(report["reporter_id"]),
                "lat": float(report["lat"]),
                "lon": float(report["lon"]),
                "timestamp": str(report["timestamp"]),
                "category": str(report["category"]),
                "symptom": str(report["symptom"]),
                "severity": int(report["severity"]) if report["severity"] is not None else None,
                "description": str(report["description"]),
                "has_photo": bool(report["has_photo"]),
            }
            conn.execute(
                """
                INSERT OR REPLACE INTO reports (
                    id, reporter_id, lat, lon, timestamp, category, symptom,
                    severity, description, has_photo
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    normalized["id"],
                    normalized["reporter_id"],
                    normalized["lat"],
                    normalized["lon"],
                    normalized["timestamp"],
                    normalized["category"],
                    normalized["symptom"],
                    normalized["severity"],
                    normalized["description"],
                    1 if normalized["has_photo"] else 0,
                ),
            )
            stored.append(normalized)
        conn.commit()
    return stored
