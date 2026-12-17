"""SQLite persistence helpers for EcoPulse.

OWNER: Yash - Flask + SQLite.
"""

from __future__ import annotations

from contextlib import closing
import os
import sqlite3
from pathlib import Path

DEFAULT_DB_PATH = Path(__file__).resolve().parent / "ecopulse.db"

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


def get_db_path(db_path: str | Path | None = None) -> Path:
    """Return the configured SQLite database file path."""
    if db_path is not None:
        return Path(db_path)
    override = os.environ.get("ECOPULSE_DB_PATH")
    return Path(override) if override else DEFAULT_DB_PATH


def get_connection(db_path: str | Path | None = None) -> sqlite3.Connection:
    """Open a SQLite connection with row access by column name."""
    target = get_db_path(db_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(target)
    conn.row_factory = sqlite3.Row
    return conn


def init_db(db_path: str | Path | None = None) -> None:
    """Create the reports table if it does not already exist."""
    with closing(get_connection(db_path)) as conn:
        with conn:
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
                    severity INTEGER NULL,
                    description TEXT NOT NULL,
                    has_photo INTEGER NOT NULL DEFAULT 0
                )
                """
            )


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


def _normalize_report_record(report: dict) -> dict:
    """Normalize a validated report dict to exact REPORT contract types."""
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


def get_all_reports(db_path: str | Path | None = None) -> list[dict]:
    """Return all stored reports ordered by timestamp ascending, then id."""
    init_db(db_path)
    with closing(get_connection(db_path)) as conn:
        rows = conn.execute(
            """
            SELECT id, reporter_id, lat, lon, timestamp, category, symptom,
                   severity, description, has_photo
            FROM reports
            ORDER BY timestamp ASC, id ASC
            """
        ).fetchall()
    return [_row_to_report(row) for row in rows]


def list_reports(db_path: str | Path | None = None) -> list[dict]:
    """Backward-compatible alias for get_all_reports()."""
    return get_all_reports(db_path=db_path)


def get_report(report_id: str, db_path: str | Path | None = None) -> dict | None:
    """Return a single REPORT dict by id, or None if not found."""
    init_db(db_path)
    with closing(get_connection(db_path)) as conn:
        row = conn.execute(
            """
            SELECT id, reporter_id, lat, lon, timestamp, category, symptom,
                   severity, description, has_photo
            FROM reports
            WHERE id = ?
            """,
            (str(report_id),),
        ).fetchone()
    return _row_to_report(row) if row is not None else None


def count_reports(db_path: str | Path | None = None) -> int:
    """Return the total number of stored reports."""
    init_db(db_path)
    with closing(get_connection(db_path)) as conn:
        row = conn.execute("SELECT COUNT(*) AS cnt FROM reports").fetchone()
    return int(row["cnt"]) if row is not None else 0


def delete_all_reports(db_path: str | Path | None = None) -> int:
    """Delete all stored reports and return the number of deleted rows."""
    init_db(db_path)
    with closing(get_connection(db_path)) as conn:
        with conn:
            row = conn.execute("SELECT COUNT(*) AS cnt FROM reports").fetchone()
            deleted = int(row["cnt"]) if row is not None else 0
            conn.execute("DELETE FROM reports")
    return deleted


def insert_report(report: dict, db_path: str | Path | None = None) -> dict:
    """Insert a single REPORT record and return it. Raises IntegrityError on duplicate id."""
    init_db(db_path)
    normalized = _normalize_report_record(report)
    with closing(get_connection(db_path)) as conn:
        with conn:
            conn.execute(
                """
                INSERT INTO reports (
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
    return normalized


def insert_reports(reports: list[dict], db_path: str | Path | None = None) -> list[dict]:
    """Insert or replace multiple REPORT records in a single transaction."""
    init_db(db_path)
    stored: list[dict] = []
    with closing(get_connection(db_path)) as conn:
        with conn:
            for report in reports:
                normalized = _normalize_report_record(report)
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
    return stored
