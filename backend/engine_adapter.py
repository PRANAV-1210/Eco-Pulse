"""Adapter around analysis.engine.reconstruct_incident with mock fallback.

OWNER: Yash - Flask + SQLite.
"""

from __future__ import annotations

MOCK_ENGINE_VERSION = "mock-0"
MOCK_WARNING = "MOCK RESULT: analysis engine unavailable"


def build_mock_result(reports: list[dict]) -> dict:
    """Build a contract-compliant MOCK ENGINE RESULT when the real engine fails."""
    return {
        "engine_version": MOCK_ENGINE_VERSION,
        "assumptions": [
            "Mock fallback result generated because analysis.engine could not be run."
        ],
        "report_assessments": [
            {
                "report_id": str(report["id"]),
                "quality_score": 0,
                "flags": [],
                "duplicate_of": None,
            }
            for report in reports
        ],
        "clusters": [],
        "unclustered": [],
        "candidates": [],
        "priority": {
            "score": 0,
            "level": "Low",
            "factors": [],
        },
        "exposure": {
            "downstream_node_ids": [],
            "assumptions": [],
        },
        "warnings": [MOCK_WARNING],
    }


def is_mock_result(result: object) -> bool:
    """Return True if result is the adapter's mock fallback payload."""
    return (
        isinstance(result, dict)
        and result.get("engine_version") == MOCK_ENGINE_VERSION
        and MOCK_WARNING in (result.get("warnings") or [])
    )


def run_reconstruction(reports: list[dict]) -> dict:
    """Run analysis.engine.reconstruct_incident(reports) or return a mock result."""
    try:
        from analysis.engine import reconstruct_incident

        return reconstruct_incident(reports)
    except Exception:
        return build_mock_result(reports)
