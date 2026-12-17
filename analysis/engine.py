"""End-to-end deterministic incident reconstruction engine for EcoPulse.

OWNER: Gourav - intelligence engine, Python standard library only.
"""

from __future__ import annotations

import json
from pathlib import Path
import sys

from analysis.candidates import rank_candidates
from analysis.clustering import cluster_reports
from analysis.evidence import assess_reports
from analysis.priority import compute_priority
from analysis.waterway import downstream_chain

ENGINE_VERSION = "0.1.0"

DEFAULT_ASSUMPTIONS: list[str] = [
    "Demo Creek waterway and flow directions are configured by the team, not measured hydrology",
    "Candidate sources are configured nodes only",
    "Reports within 2.0 km and 36 h of each other in the same incident group are linked (single-link)",
    "Duplicate = same reporter, same symptom, within 0.3 km and 6 h",
    "Scores are heuristic investigation priorities, not probabilities",
    "All demo data is synthetic",
]

BASE_WARNING = (
    "Synthetic demo data on a fictional waterway; results are investigation leads, not findings."
)


def _empty_result(warnings: list[str] | None = None) -> dict:
    """Return the empty ENGINE RESULT contract shape."""
    return {
        "engine_version": ENGINE_VERSION,
        "assumptions": list(DEFAULT_ASSUMPTIONS),
        "report_assessments": [],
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
        "warnings": list(warnings) if warnings is not None else [],
    }


def reconstruct_incident(reports: list[dict] | None) -> dict:
    """Run screening, clustering, candidate ranking, and priority triage."""
    try:
        safe_reports: list[dict] = [] if reports is None else list(reports)

        full_assessments = assess_reports(safe_reports)
        contract_assessments = [
            {
                "report_id": a["report_id"],
                "quality_score": a["quality_score"],
                "flags": list(a["flags"]),
                "duplicate_of": a["duplicate_of"],
            }
            for a in full_assessments
        ]

        clusters, unclustered = cluster_reports(safe_reports, full_assessments)

        reports_by_id = {
            str(r["id"]): r
            for r in safe_reports
            if isinstance(r, dict) and "id" in r
        }
        assess_by_id = {
            str(a["report_id"]): a
            for a in full_assessments
            if isinstance(a, dict) and "report_id" in a
        }

        warnings: list[str] = [BASE_WARNING]

        if not clusters:
            candidates: list[dict] = []
            priority = {
                "score": 0,
                "level": "Low",
                "factors": [
                    {
                        "name": "No suspected incident",
                        "points": 0,
                        "explanation": (
                            "No group of related reports met the minimum size "
                            "and reporter count."
                        ),
                    }
                ],
            }
            exposure = {
                "downstream_node_ids": [],
                "assumptions": [],
            }
            warnings.append(
                "No suspected incident cluster met minimum size and independent-reporter criteria."
            )
        else:
            top_cluster = clusters[0]
            if len(clusters) > 1:
                warnings.append(
                    f"Detected {len(clusters)} suspected clusters; only the top "
                    f"cluster ({top_cluster['cluster_id']}) is ranked for candidate sources."
                )

            candidates = rank_candidates(top_cluster, safe_reports, full_assessments)
            top_candidate = candidates[0] if candidates else None

            member_ids = [str(rid) for rid in top_cluster.get("report_ids", [])]
            member_reports = [
                reports_by_id[rid] for rid in member_ids if rid in reports_by_id
            ]
            member_assessments = [
                assess_by_id[rid] for rid in member_ids if rid in assess_by_id
            ]

            priority = compute_priority(
                top_cluster, member_assessments, member_reports, top_candidate
            )

            if top_candidate is not None:
                exposure = {
                    "downstream_node_ids": downstream_chain(
                        str(top_candidate["node_id"])
                    ),
                    "assumptions": [
                        "Flow direction is configured by the team",
                        "No travel-time or dilution model is applied",
                        "Exposure list reflects configured downstream nodes from the top candidate lead, not measured contaminant transport",
                    ],
                }
            else:
                exposure = {
                    "downstream_node_ids": [],
                    "assumptions": [],
                }

            if len(candidates) >= 2 and (
                candidates[0]["score"] - candidates[1]["score"]
            ) < 10:
                warnings.append("Top candidates are close; verify more than one site")

            disputed_ids = [
                a["report_id"]
                for a in member_assessments
                if any(
                    isinstance(f, str) and f.startswith("disputed_by:")
                    for f in (a.get("flags") or [])
                )
            ]
            if disputed_ids:
                warnings.append(
                    f"Cluster includes report(s) with disputed_by flags: {', '.join(disputed_ids)}."
                )

            low_quality_ids = [
                a["report_id"]
                for a in member_assessments
                if int(a.get("quality_score", 0)) < 60
            ]
            if low_quality_ids:
                warnings.append(
                    f"Cluster includes report(s) with quality score under 60: {', '.join(low_quality_ids)}."
                )

            if top_candidate is not None and top_candidate.get(
                "contradicting_report_ids"
            ):
                contra_str = ", ".join(top_candidate["contradicting_report_ids"])
                warnings.append(
                    f"Top candidate {top_candidate['node_id']} ({top_candidate['name']}) "
                    f"has contradicting upstream report(s): {contra_str}."
                )

            distinct_reporters = {
                str(r.get("reporter_id")).strip()
                for r in member_reports
                if r.get("reporter_id") is not None and str(r.get("reporter_id")).strip()
            }
            if len(distinct_reporters) < 3:
                warnings.append(
                    f"Fewer than 3 distinct reporters ({len(distinct_reporters)}) in top suspected cluster."
                )

        result = {
            "engine_version": ENGINE_VERSION,
            "assumptions": list(DEFAULT_ASSUMPTIONS),
            "report_assessments": contract_assessments,
            "clusters": clusters,
            "unclustered": unclustered,
            "candidates": candidates,
            "priority": priority,
            "exposure": exposure,
            "warnings": warnings,
        }
        # Guarantee JSON-serializability before returning.
        json.dumps(result)
        return result
    except Exception as exc:
        return _empty_result(warnings=[f"Engine error: {exc}"])


if __name__ == "__main__":
    from analysis.demo_data import DEMO_REPORTS

    output = reconstruct_incident(DEMO_REPORTS)
    serialized = json.dumps(output, indent=2)
    print(serialized)

    if "--write" in sys.argv[1:]:
        out_path = Path(__file__).resolve().parent / "sample_engine_output.json"
        out_path.write_text(serialized + "\n", encoding="utf-8")
