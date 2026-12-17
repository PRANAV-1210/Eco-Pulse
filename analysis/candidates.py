"""Candidate source location ranking for suspected water incident clusters.

OWNER: Gourav - intelligence engine, Python standard library only.
Note: Produces heuristic investigation-lead rankings along the configured
synthetic waterway topology, not hydrological modeling or verified attribution.
"""

from __future__ import annotations

from datetime import datetime, timezone

from analysis.common import parse_ts
from analysis.waterway import (
    NODES,
    channel_distance_km,
    downstream_chain,
    haversine_km,
    nearest_node,
)

ON_CHANNEL_MAX_KM = 1.0
TIMING_LAG_TOLERANCE_HOURS = 3.0


def _to_naive_utc(ts: datetime) -> datetime:
    """Normalize timezone-aware datetime to naive UTC for ordering and subtraction."""
    if ts.tzinfo is not None:
        return ts.astimezone(timezone.utc).replace(tzinfo=None)
    return ts


def _report_weight(assessment: dict) -> float:
    """Compute report weight from quality_score, halved if disputed_by any report."""
    q_score = float(assessment.get("quality_score", 0))
    w = q_score / 100.0
    flags = assessment.get("flags") or []
    if any(isinstance(flag, str) and flag.startswith("disputed_by:") for flag in flags):
        w *= 0.5
    return w


def rank_candidates(
    cluster: dict, reports: list[dict], assessments: list[dict]
) -> list[dict]:
    """Rank candidate waterway nodes as investigation leads for a suspected cluster."""
    reports_by_id: dict[str, dict] = {
        str(r["id"]): r
        for r in (reports or [])
        if isinstance(r, dict) and "id" in r
    }
    assess_by_id: dict[str, dict] = {
        str(a["report_id"]): a
        for a in (assessments or [])
        if isinstance(a, dict) and "report_id" in a
    }

    member_ids = [
        str(rid) for rid in ((cluster or {}).get("report_ids") or [])
    ]

    # Map on-channel cluster member reports to their nearest waterway node.
    on_channel: list[dict] = []
    for rid in member_ids:
        rep = reports_by_id.get(rid)
        if not rep:
            continue
        lat = rep.get("lat")
        lon = rep.get("lon")
        if not isinstance(lat, (int, float)) or not isinstance(lon, (int, float)):
            continue
        node_id, dist_km = nearest_node(float(lat), float(lon))
        if dist_km > ON_CHANNEL_MAX_KM:
            continue
        assessment = assess_by_id.get(rid, {})
        ts = parse_ts(rep.get("timestamp"))
        on_channel.append(
            {
                "id": rid,
                "report": rep,
                "node_id": node_id,
                "weight": _report_weight(assessment),
                "ts": ts,
                "ts_utc": _to_naive_utc(ts) if ts is not None else None,
            }
        )

    total_on_channel_weight = sum(item["weight"] for item in on_channel)

    candidate_results: list[dict] = []
    for cand_id, cand_node in NODES.items():
        if not cand_node.get("candidate"):
            continue

        cand_downstream = set(downstream_chain(cand_id))
        explained: list[dict] = []
        contradicting: list[dict] = []
        unexplained: list[dict] = []

        for item in on_channel:
            rep_node = item["node_id"]
            symptom = str(item["report"].get("symptom") or "")
            if rep_node == cand_id or rep_node in cand_downstream:
                explained.append(item)
            elif (
                rep_node != cand_id
                and cand_id in downstream_chain(rep_node)
                and symptom != "no_visible_issue"
            ):
                contradicting.append(item)
            else:
                unexplained.append(item)

        explained_ids = [item["id"] for item in explained]
        contradicting_ids = [item["id"] for item in contradicting]
        unexplained_ids = [item["id"] for item in unexplained]

        reasons: list[str] = []
        if explained_ids:
            reasons.append(
                f"Explains {len(explained_ids)} of {len(on_channel)} on-channel "
                f"reports: {', '.join(explained_ids)}."
            )
        else:
            reasons.append(
                f"Explains 0 of {len(on_channel)} on-channel reports."
            )

        if not explained:
            score = 0
            reasons.append("Coverage: 0.0/40 points.")
            reasons.append("Source adjacency: 0.0/20 points.")
            reasons.append("Timing consistency: 0.0/15 points.")
            reasons.append("Reporter independence: 0.0/10 points.")
            penalty = min(
                30.0, 15.0 * sum(item["weight"] for item in contradicting)
            )
            reasons.append(
                f"Contradiction penalty: -{round(penalty, 1)} points "
                f"({len(contradicting_ids)} upstream contradicting report(s))."
            )
        else:
            # 1. Coverage (max 40)
            explained_weight = sum(item["weight"] for item in explained)
            coverage = (
                40.0 * (explained_weight / total_on_channel_weight)
                if total_on_channel_weight > 0.0
                else 0.0
            )

            # 2. Source adjacency (max 20) from earliest explained report
            explained_sorted_time = sorted(
                explained,
                key=lambda it: (
                    0 if it["ts_utc"] is not None else 1,
                    it["ts_utc"] or datetime.max,
                    it["id"],
                ),
            )
            earliest = explained_sorted_time[0]
            earliest_dist = haversine_km(
                float(earliest["report"]["lat"]),
                float(earliest["report"]["lon"]),
                float(cand_node["lat"]),
                float(cand_node["lon"]),
            )
            adjacency = 20.0 * max(0.0, 1.0 - earliest_dist / 3.0)

            # 3. Timing consistency (max 15) across pairs with different channel distances
            consistent_pairs = 0
            total_pairs = 0
            for i in range(len(explained)):
                for j in range(i + 1, len(explained)):
                    a = explained[i]
                    b = explained[j]
                    if a["ts_utc"] is None or b["ts_utc"] is None:
                        continue
                    d_a = channel_distance_km(cand_id, a["node_id"])
                    d_b = channel_distance_km(cand_id, b["node_id"])
                    if d_a is None or d_b is None or abs(d_a - d_b) < 1e-9:
                        continue
                    total_pairs += 1
                    near_item, far_item = (a, b) if d_a < d_b else (b, a)
                    delta_hours = (
                        far_item["ts_utc"] - near_item["ts_utc"]
                    ).total_seconds() / 3600.0
                    if delta_hours >= -TIMING_LAG_TOLERANCE_HOURS:
                        consistent_pairs += 1

            if total_pairs == 0:
                timing = 7.0
                timing_detail = "no channel-separated pairs; default 7/15"
            else:
                timing = 15.0 * (consistent_pairs / total_pairs)
                timing_detail = (
                    f"{consistent_pairs}/{total_pairs} channel-ordered pairs consistent"
                )

            # 4. Reporter independence (max 10)
            distinct_reporters = {
                str(item["report"].get("reporter_id")).strip()
                for item in explained
                if item["report"].get("reporter_id") is not None
                and str(item["report"].get("reporter_id")).strip()
            }
            independence = 10.0 * min(len(distinct_reporters), 5) / 5.0

            # 5. Contradiction penalty (max 30)
            penalty = min(
                30.0, 15.0 * sum(item["weight"] for item in contradicting)
            )

            raw_score = coverage + adjacency + timing + independence - penalty
            score = max(0, min(100, int(round(raw_score))))

            reasons.append(f"Coverage: {round(coverage, 1)}/40 points.")
            reasons.append(
                f"Source adjacency: {round(adjacency, 1)}/20 points "
                f"(earliest explained report {earliest['id']} is "
                f"{round(earliest_dist, 2)} km from {cand_node['name']})."
            )
            reasons.append(
                f"Timing consistency: {round(timing, 1)}/15 points ({timing_detail})."
            )
            reasons.append(
                f"Reporter independence: {round(independence, 1)}/10 points "
                f"({len(distinct_reporters)} distinct reporters among explained)."
            )
            reasons.append(
                f"Contradiction penalty: -{round(penalty, 1)} points "
                f"({len(contradicting_ids)} upstream contradicting report(s))."
            )

        for item in contradicting:
            node_name = NODES[item["node_id"]]["name"]
            symptom = item["report"].get("symptom") or "unknown"
            reasons.append(
                f"{item['id']} is upstream of this site at {node_name} "
                f"({symptom}), which argues against it as the origin"
            )

        if unexplained_ids:
            reasons.append(
                f"{len(unexplained_ids)} unexplained on-channel report(s) lie on a "
                f"different branch: {', '.join(unexplained_ids)}."
            )
        else:
            reasons.append(
                "0 unexplained on-channel reports on a different branch."
            )

        reasons.append("Heuristic investigation-priority score, not a probability.")

        candidate_results.append(
            {
                "node_id": cand_id,
                "name": cand_node["name"],
                "lat": float(cand_node["lat"]),
                "lon": float(cand_node["lon"]),
                "score": score,
                "explained_report_ids": explained_ids,
                "contradicting_report_ids": contradicting_ids,
                "reasons": reasons,
            }
        )

    candidate_results.sort(key=lambda c: (-c["score"], c["node_id"]))
    return candidate_results


if __name__ == "__main__":
    from analysis.clustering import cluster_reports
    from analysis.demo_data import DEMO_REPORTS
    from analysis.evidence import assess_reports

    demo_assessments = assess_reports(DEMO_REPORTS)
    demo_clusters, _ = cluster_reports(DEMO_REPORTS, demo_assessments)
    if not demo_clusters:
        print("No clusters found.")
    else:
        ranked = rank_candidates(demo_clusters[0], DEMO_REPORTS, demo_assessments)
        for cand in ranked:
            print(f"[{cand['node_id']}] {cand['name']} — score={cand['score']}")
            print(f"  explained:     {cand['explained_report_ids']}")
            print(f"  contradicting: {cand['contradicting_report_ids']}")
            print("  reasons:")
            for reason in cand["reasons"]:
                print(f"    - {reason}")
