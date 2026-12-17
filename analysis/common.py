"""Shared standard-library utilities for EcoPulse analysis modules.

OWNER: Gourav - intelligence engine, Python standard library only.
"""

from __future__ import annotations

from datetime import datetime, timezone
import math

from analysis.waterway import haversine_km

_WATER_CATEGORIES = {"water_pollution", "wildlife_death"}


def parse_ts(s: object) -> datetime | None:
    """Parse an ISO-8601 timestamp string; return None if missing or invalid."""
    if not isinstance(s, str):
        return None
    text = s.strip()
    if not text:
        return None
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        return None


def _to_comparable_dt(ts: datetime) -> datetime:
    """Normalize timezone-aware datetimes to naive UTC for safe subtraction."""
    if ts.tzinfo is not None:
        return ts.astimezone(timezone.utc).replace(tzinfo=None)
    return ts


def hours_between(ts_a: datetime | None, ts_b: datetime | None) -> float | None:
    """Return absolute hours between two datetimes, or None if either is None."""
    if ts_a is None or ts_b is None:
        return None
    a = _to_comparable_dt(ts_a) if (ts_a.tzinfo is None) != (ts_b.tzinfo is None) else ts_a
    b = _to_comparable_dt(ts_b) if (ts_a.tzinfo is None) != (ts_b.tzinfo is None) else ts_b
    return abs((a - b).total_seconds()) / 3600.0


def incident_group(report: dict | None) -> str:
    """Map a report's category and symptom to its screening incident group."""
    rep = report if isinstance(report, dict) else {}
    category = rep.get("category")
    symptom = rep.get("symptom")

    if category in _WATER_CATEGORIES and symptom != "no_visible_issue":
        return "water"
    if category == "illegal_dumping":
        return "dumping"
    if category == "air_pollution":
        return "air"
    if category == "deforestation":
        return "forest"
    return "other"


def is_valid_location(report: dict | None) -> bool:
    """Return True when report has numeric lat in [-90, 90] and lon in [-180, 180]."""
    if not isinstance(report, dict):
        return False
    lat = report.get("lat")
    lon = report.get("lon")
    if isinstance(lat, bool) or isinstance(lon, bool):
        return False
    if not isinstance(lat, (int, float)) or not isinstance(lon, (int, float)):
        return False
    if not (math.isfinite(lat) and math.isfinite(lon)):
        return False
    return -90.0 <= float(lat) <= 90.0 and -180.0 <= float(lon) <= 180.0


def distance_km(a: dict | None, b: dict | None) -> float | None:
    """Return haversine distance in km between two reports, or None if invalid location."""
    if not is_valid_location(a) or not is_valid_location(b):
        return None
    return haversine_km(
        float(a["lat"]),  # type: ignore[index]
        float(a["lon"]),  # type: ignore[index]
        float(b["lat"]),  # type: ignore[index]
        float(b["lon"]),  # type: ignore[index]
    )
