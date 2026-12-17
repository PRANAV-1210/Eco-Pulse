"""Deterministic spatio-temporal single-link clustering for EcoPulse.

OWNER: Gourav - intelligence engine, Python standard library only.
"""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone

from analysis.common import (
    distance_km,
    hours_between,
    incident_group,
    is_valid_location,
    parse_ts,
)
from analysis.waterway import NODES, nearest_node

LINK_KM = 2.0
LINK_HOURS = 36.0
MIN_REPORTS = 3
MIN_REPORTERS = 2


class _UnionFind:
    """Disjoint-set structure for deterministic single-link clustering."""

    def __init__(self, n: int) -> None:
        self.parent = list(range(n))

    def find(self, x: int) -> int:
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def union(self, a: int, b: int) -> None:
        ra = self.find(a)
        rb = self.find(b)
        if ra != rb:
            if ra < rb:
                self.parent[rb] = ra
            else:
                self.parent[ra] = rb


def _to_naive_utc(ts: datetime) -> datetime:
    """Normalize timezone-aware datetime to naive UTC for ordering."""
    if ts.tzinfo is not None:
        return ts.astimezone(timezone.utc).replace(tzinfo=None)
    return ts


def cluster_reports(
    reports: list[dict], assessments: list[dict]
) -> tuple[list[dict], list[dict]]:
    """Group eligible reports into suspected incident clusters and unclustered entries."""
    if not reports:
        return [], []

    assess_by_id: dict[str, dict] = {
        str(a["report_id"]): a
        for a in (assessments or [])
        if isinstance(a, dict) and "report_id" in a
    }

    unclustered_by_idx: dict[int, dict] = {}
    eligible: list[dict] = []

    # Step 1: Eligibility check.
    for idx, raw_rep in enumerate(reports):
        rep = raw_rep if isinstance(raw_rep, dict) else {}
        rep_id = str(rep.get("id")) if rep.get("id") is not None else f"unknown-{idx}"
        assessment = assess_by_id.get(rep_id, {})

        dup_of = assessment.get("duplicate_of")
        if dup_of is not None:
            unclustered_by_idx[idx] = {
                "report_id": rep_id,
                "reason": f"duplicate of {dup_of}",
            }
            continue

        if not is_valid_location(rep):
            unclustered_by_idx[idx] = {
                "report_id": rep_id,
                "reason": "invalid location",
            }
            continue

        parsed = parse_ts(rep.get("timestamp"))
        if parsed is None:
            unclustered_by_idx[idx] = {
                "report_id": rep_id,
                "reason": "invalid timestamp",
            }
            continue

        symptom = rep.get("symptom")
        if symptom == "no_visible_issue":
            unclustered_by_idx[idx] = {
                "report_id": rep_id,
                "reason": "no_visible_issue report (kept as contradicting evidence, not clustered)",
            }
            continue

        group = incident_group(rep)
        if group == "other":
            unclustered_by_idx[idx] = {
                "report_id": rep_id,
                "reason": "category not supported for clustering",
            }
            continue

        eligible.append(
            {
                "orig_idx": idx,
                "id": rep_id,
                "report": rep,
                "ts": parsed,
                "ts_sort": _to_naive_utc(parsed),
                "group": group,
                "quality_score": int(assessment.get("quality_score", 0)),
            }
        )

    # Step 2: Single-link clustering sorted by (timestamp, id).
    eligible.sort(key=lambda item: (item["ts_sort"], item["id"]))
    m = len(eligible)
    uf = _UnionFind(m)
    links: list[tuple[int, int, str, str, float, float]] = []

    for i in range(m):
        a = eligible[i]
        for j in range(i + 1, m):
            b = eligible[j]
            if a["group"] != b["group"]:
                continue
            hrs = hours_between(a["ts"], b["ts"])
            if hrs is None or hrs > LINK_HOURS:
                continue
            dist = distance_km(a["report"], b["report"])
            if dist is None or dist > LINK_KM:
                continue
            uf.union(i, j)
            links.append((i, j, a["id"], b["id"], dist, hrs))

    components: dict[int, list[int]] = {}
    for i in range(m):
        root = uf.find(i)
        components.setdefault(root, []).append(i)

    # Step 3: Validate components against MIN_REPORTS and MIN_REPORTERS.
    valid_components: list[list[int]] = []
    for comp_indices in components.values():
        distinct_reporters = {
            str(eligible[i]["report"].get("reporter_id")).strip()
            for i in comp_indices
            if eligible[i]["report"].get("reporter_id") is not None
            and str(eligible[i]["report"].get("reporter_id")).strip()
        }
        if len(comp_indices) >= MIN_REPORTS and len(distinct_reporters) >= MIN_REPORTERS:
            valid_components.append(comp_indices)
        else:
            reason = (
                "isolated: no related report within 2.0 km and 36 h"
                if len(comp_indices) == 1
                else "group too small to be a suspected incident"
            )
            for i in comp_indices:
                item = eligible[i]
                unclustered_by_idx[item["orig_idx"]] = {
                    "report_id": item["id"],
                    "reason": reason,
                }

    # Step 4: Build cluster objects ordered by total member severity (highest first).
    def _component_sort_key(comp_indices: list[int]) -> tuple[int, int, datetime, str]:
        total_sev = sum(
            int(eligible[i]["report"].get("severity") or 0) for i in comp_indices
        )
        first = eligible[comp_indices[0]]
        return (-total_sev, -len(comp_indices), first["ts_sort"], first["id"])

    valid_components.sort(key=_component_sort_key)

    clusters: list[dict] = []
    for cluster_num, comp_indices in enumerate(valid_components, start=1):
        comp_set = set(comp_indices)
        members = [eligible[i] for i in comp_indices]
        # Members are already sorted by (ts_sort, id).
        report_ids = [item["id"] for item in members]
        category_group = members[0]["group"]
        start_str = str(members[0]["report"].get("timestamp"))
        end_str = str(members[-1]["report"].get("timestamp"))

        # Weighted centroid hotspot.
        weighted_lat = 0.0
        weighted_lon = 0.0
        total_weight = 0.0
        for item in members:
            rep = item["report"]
            sev = rep.get("severity")
            sev_val = float(sev) if isinstance(sev, (int, float)) and not isinstance(sev, bool) else 2.0
            if sev_val == 0.0:
                sev_val = 2.0
            weight = sev_val * (float(item["quality_score"]) / 100.0)
            weighted_lat += float(rep["lat"]) * weight
            weighted_lon += float(rep["lon"]) * weight
            total_weight += weight

        if total_weight > 0.0:
            hotspot_lat = round(weighted_lat / total_weight, 4)
            hotspot_lon = round(weighted_lon / total_weight, 4)
        else:
            hotspot_lat = round(
                sum(float(item["report"]["lat"]) for item in members) / len(members), 4
            )
            hotspot_lon = round(
                sum(float(item["report"]["lon"]) for item in members) / len(members), 4
            )

        # Timeline entries sorted by time.
        timeline: list[dict] = []
        for item in members:
            rep = item["report"]
            symptom = rep.get("symptom") or "unknown"
            sev = rep.get("severity")
            sev_label = str(sev) if sev is not None else "unknown"
            node_id, _ = nearest_node(float(rep["lat"]), float(rep["lon"]))
            node_name = NODES[node_id]["name"] if node_id in NODES else "unknown location"
            timeline.append(
                {
                    "report_id": item["id"],
                    "timestamp": str(rep.get("timestamp")),
                    "summary": f"{symptom} (severity {sev_label}) near {node_name}",
                }
            )

        # Explanation bullets (why_connected).
        distinct_reporters = {
            str(item["report"].get("reporter_id")).strip()
            for item in members
            if item["report"].get("reporter_id") is not None
            and str(item["report"].get("reporter_id")).strip()
        }
        span_hours = hours_between(members[0]["ts"], members[-1]["ts"]) or 0.0

        max_spread_km = 0.0
        for idx_a in range(len(members)):
            for idx_b in range(idx_a + 1, len(members)):
                d = distance_km(members[idx_a]["report"], members[idx_b]["report"])
                if d is not None and d > max_spread_km:
                    max_spread_km = d

        symptom_counts = Counter(
            str(item["report"].get("symptom") or "unknown") for item in members
        )
        symptoms_desc = ", ".join(
            f"{sym} ({cnt})" for sym, cnt in sorted(symptom_counts.items())
        )

        comp_links = [
            (id_a, id_b, km, hrs)
            for (ia, ib, id_a, id_b, km, hrs) in links
            if ia in comp_set and ib in comp_set
        ]
        comp_links.sort(key=lambda lk: (lk[2], lk[3], lk[0], lk[1]))

        why_connected: list[str] = [
            f"{len(members)} reports from {len(distinct_reporters)} distinct reporters in '{category_group}' group",
            f"Time span: {round(span_hours, 2)} hours",
            f"Maximum spatial spread between members: {round(max_spread_km, 2)} km",
            f"Observed symptoms: {symptoms_desc}",
        ]
        for id_a, id_b, km, hrs in comp_links[:6]:
            why_connected.append(
                f"{id_a} - {id_b}: {round(km, 2)} km apart, {round(hrs, 2)} h apart"
            )

        clusters.append(
            {
                "cluster_id": f"C{cluster_num}",
                "report_ids": report_ids,
                "category_group": category_group,
                "start": start_str,
                "end": end_str,
                "hotspot": {"lat": hotspot_lat, "lon": hotspot_lon},
                "timeline": timeline,
                "why_connected": why_connected,
            }
        )

    unclustered = [unclustered_by_idx[idx] for idx in sorted(unclustered_by_idx)]
    return clusters, unclustered


if __name__ == "__main__":
    from analysis.demo_data import DEMO_REPORTS
    from analysis.evidence import assess_reports

    demo_assessments = assess_reports(DEMO_REPORTS)
    demo_clusters, demo_unclustered = cluster_reports(DEMO_REPORTS, demo_assessments)

    print(f"Suspected clusters ({len(demo_clusters)}):")
    for clu in demo_clusters:
        print(f"\n[{clu['cluster_id']}] group={clu['category_group']} members={clu['report_ids']}")
        print(f"  start={clu['start']}  end={clu['end']}")
        print(f"  hotspot={clu['hotspot']}")
        print("  why_connected:")
        for line in clu["why_connected"]:
            print(f"    - {line}")

    print(f"\nUnclustered reports ({len(demo_unclustered)}):")
    for entry in demo_unclustered:
        print(f"  {entry['report_id']}: {entry['reason']}")
