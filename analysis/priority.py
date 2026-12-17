"""Heuristic investigation-priority scoring for suspected incident clusters.

OWNER: Gourav - intelligence engine, Python standard library only.
Note: Priority scores and levels are heuristic triage aids for human
investigators, not validated probabilities or confirmed findings.
"""

from __future__ import annotations

from analysis.common import hours_between, parse_ts
from analysis.waterway import NODES, downstream_chain


def _priority_level(score: int) -> str:
    """Map numeric priority score (0-100) to triage level."""
    if score < 35:
        return "Low"
    if score < 55:
        return "Medium"
    if score < 75:
        return "High"
    return "Critical"


def compute_priority(
    cluster: dict,
    member_assessments: list[dict],
    member_reports: list[dict],
    top_candidate: dict | None,
) -> dict:
    """Compute heuristic investigation priority score, level, and factor breakdown."""
    safe_reports = [r for r in (member_reports or []) if isinstance(r, dict)]
    safe_assessments = [a for a in (member_assessments or []) if isinstance(a, dict)]

    # 1. Severity (max 25): mean of top 3 severities (ignoring None) / 5 * 25.
    severities = sorted(
        (
            int(r["severity"])
            for r in safe_reports
            if isinstance(r.get("severity"), int)
            and not isinstance(r.get("severity"), bool)
        ),
        reverse=True,
    )
    top_sevs = severities[:3]
    if top_sevs:
        mean_top_sev = sum(top_sevs) / len(top_sevs)
        sev_pts = round((mean_top_sev / 5.0) * 25.0, 1)
        sev_exp = (
            f"Top {len(top_sevs)} report severities average "
            f"{round(mean_top_sev, 2)}/5 ({top_sevs})."
        )
    else:
        sev_pts = 0.0
        sev_exp = "No numeric severity values were provided in cluster reports."

    # 2. Independent reporters (max 20): 20 * min(distinct reporters, 8) / 8.
    distinct_reporters = {
        str(r.get("reporter_id")).strip()
        for r in safe_reports
        if r.get("reporter_id") is not None and str(r.get("reporter_id")).strip()
    }
    num_reporters = len(distinct_reporters)
    rep_pts = round(20.0 * min(num_reporters, 8) / 8.0, 1)
    rep_exp = (
        f"{num_reporters} distinct reporter(s) contributed to this suspected cluster "
        f"(capped at 8 for full 20 points)."
    )

    # 3. Evidence quality (max 15): mean quality_score / 100 * 15.
    if safe_assessments:
        mean_q = sum(float(a.get("quality_score", 0)) for a in safe_assessments) / len(
            safe_assessments
        )
        qual_pts = round((mean_q / 100.0) * 15.0, 1)
        qual_exp = (
            f"Member reports have a mean evidence quality score of "
            f"{round(mean_q, 1)}/100."
        )
    else:
        qual_pts = 0.0
        qual_exp = "No member report quality assessments were available."

    # 4. Wildlife impact (max 10): 10 if any member has symptom fish_death, else 0.
    fish_death_count = sum(
        1 for r in safe_reports if r.get("symptom") == "fish_death"
    )
    wildlife_pts = 10.0 if fish_death_count > 0 else 0.0
    if fish_death_count > 0:
        wildlife_exp = (
            f"{fish_death_count} member report(s) describe suspected fish_death."
        )
    else:
        wildlife_exp = "No fish_death symptom was reported in this cluster."

    # 5. Sensitive receptor (max 15): 15 if downstream chain of top_candidate has kind "lake".
    lake_nodes: list[str] = []
    if isinstance(top_candidate, dict) and top_candidate.get("node_id"):
        chain = downstream_chain(str(top_candidate["node_id"]))
        lake_nodes = [
            nid
            for nid in chain
            if nid in NODES and NODES[nid].get("kind") == "lake"
        ]
    receptor_pts = 15.0 if lake_nodes else 0.0
    if lake_nodes:
        lake_names = ", ".join(NODES[nid]["name"] for nid in lake_nodes)
        receptor_exp = (
            f"Configured downstream chain from {top_candidate['node_id']} reaches "
            f"sensitive lake receptor(s): {lake_names}."
        )
    else:
        receptor_exp = (
            "No downstream lake receptor is linked to a top candidate node."
        )

    # 6. Persistence (max 10): 10 * min(span_hours, 48) / 48.
    start_ts = parse_ts((cluster or {}).get("start"))
    end_ts = parse_ts((cluster or {}).get("end"))
    span_hours = hours_between(start_ts, end_ts) or 0.0
    persist_pts = round(10.0 * min(span_hours, 48.0) / 48.0, 1)
    persist_exp = (
        f"Suspected cluster spans {round(span_hours, 2)} hours "
        f"(48 hours yields maximum 10 points)."
    )

    # 7. Source lead strength (max 5): 5 * top_candidate score / 100 (0 if none).
    if isinstance(top_candidate, dict) and top_candidate.get("score") is not None:
        cand_score = float(top_candidate["score"])
        lead_pts = round(5.0 * cand_score / 100.0, 1)
        lead_exp = (
            f"Top candidate lead {top_candidate.get('node_id')} scored "
            f"{int(cand_score)}/100."
        )
    else:
        lead_pts = 0.0
        lead_exp = "No candidate source node was available for this cluster."

    factors = [
        {"name": "Severity", "points": sev_pts, "explanation": sev_exp},
        {
            "name": "Independent reporters",
            "points": rep_pts,
            "explanation": rep_exp,
        },
        {
            "name": "Evidence quality",
            "points": qual_pts,
            "explanation": qual_exp,
        },
        {
            "name": "Wildlife impact",
            "points": wildlife_pts,
            "explanation": wildlife_exp,
        },
        {
            "name": "Sensitive receptor",
            "points": receptor_pts,
            "explanation": receptor_exp,
        },
        {"name": "Persistence", "points": persist_pts, "explanation": persist_exp},
        {
            "name": "Source lead strength",
            "points": lead_pts,
            "explanation": lead_exp,
        },
    ]

    total_score = max(
        0, min(100, int(round(sum(factor["points"] for factor in factors))))
    )
    return {
        "score": total_score,
        "level": _priority_level(total_score),
        "factors": factors,
    }
