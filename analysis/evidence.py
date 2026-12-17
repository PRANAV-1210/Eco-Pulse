"""Deterministic evidence quality assessment, duplicate detection, and contradiction checks.

OWNER: Gourav - intelligence engine, Python standard library only.
"""

from __future__ import annotations

from datetime import datetime, timezone

from analysis.common import (
    distance_km,
    hours_between,
    incident_group,
    is_valid_location,
    parse_ts,
)

CONSISTENT_SYMPTOMS: dict[str, set[str]] = {
    "water_pollution": {"discoloration", "foam", "foul_odor", "no_visible_issue"},
    "wildlife_death": {"fish_death", "foul_odor"},
    "illegal_dumping": {"dumping", "foul_odor"},
    "air_pollution": {"smoke", "foul_odor"},
    "deforestation": {"tree_felling"},
}

DUPLICATE_MAX_DISTANCE_KM = 0.3
DUPLICATE_MAX_HOURS = 6.0
DUPLICATE_SCORE_CAP = 30

CORROBORATION_MAX_DISTANCE_KM = 1.5
CORROBORATION_MAX_HOURS = 24.0

CONTRADICTION_MAX_DISTANCE_KM = 1.0
CONTRADICTION_MAX_HOURS = 3.0


def _sort_key_for_dt(ts: datetime | None, index: int) -> tuple[int, float, int]:
    """Chronological sort key placing valid timestamps first, then list order."""
    if ts is None:
        return (1, 0.0, index)
    normalized = ts.astimezone(timezone.utc).replace(tzinfo=None) if ts.tzinfo else ts
    return (0, normalized.timestamp(), index)


def _valid_severity(val: object) -> bool:
    """Return True if severity is an integer in [1, 5] (excluding bool)."""
    return isinstance(val, int) and not isinstance(val, bool) and 1 <= val <= 5


def _safe_str(val: object) -> str:
    """Convert optional string field safely to stripped string."""
    return val.strip() if isinstance(val, str) else ""


def assess_reports(reports: list[dict]) -> list[dict]:
    """Assess report quality, duplicates, corroboration, and contradictions."""
    if not reports:
        return []

    n = len(reports)
    safe_reports: list[dict] = [r if isinstance(r, dict) else {} for r in reports]
    report_ids: list[str] = [
        str(r.get("id")) if r.get("id") is not None else f"unknown-{idx}"
        for idx, r in enumerate(safe_reports)
    ]
    parsed_ts: list[datetime | None] = [parse_ts(r.get("timestamp")) for r in safe_reports]
    valid_locs: list[bool] = [is_valid_location(r) for r in safe_reports]
    groups: list[str] = [incident_group(r) for r in safe_reports]

    # Step 1: Duplicate detection in chronological order.
    duplicate_of: list[str | None] = [None] * n
    chrono_indices = sorted(range(n), key=lambda i: _sort_key_for_dt(parsed_ts[i], i))
    non_duplicate_indices: list[int] = []

    for idx in chrono_indices:
        rep = safe_reports[idx]
        reporter = _safe_str(rep.get("reporter_id"))
        symptom = _safe_str(rep.get("symptom"))
        ts = parsed_ts[idx]

        matched_earlier_id: str | None = None
        if reporter and symptom and ts is not None and valid_locs[idx]:
            for prev_idx in non_duplicate_indices:
                prev_rep = safe_reports[prev_idx]
                if _safe_str(prev_rep.get("reporter_id")) != reporter:
                    continue
                if _safe_str(prev_rep.get("symptom")) != symptom:
                    continue
                hrs = hours_between(ts, parsed_ts[prev_idx])
                if hrs is None or hrs > DUPLICATE_MAX_HOURS:
                    continue
                dist = distance_km(rep, prev_rep)
                if dist is not None and dist <= DUPLICATE_MAX_DISTANCE_KM:
                    matched_earlier_id = report_ids[prev_idx]
                    break

        if matched_earlier_id is not None:
            duplicate_of[idx] = matched_earlier_id
        else:
            non_duplicate_indices.append(idx)

    # Step 2: Score components and quality flags.
    breakdowns: list[dict[str, int]] = []
    scores: list[int] = []
    flags_list: list[list[str]] = []

    for idx in range(n):
        rep = safe_reports[idx]
        flags: list[str] = []

        loc_pts = 15 if valid_locs[idx] else 0
        if loc_pts == 0:
            flags.append("invalid_location")

        ts_pts = 15 if parsed_ts[idx] is not None else 0
        if ts_pts == 0:
            flags.append("invalid_timestamp")

        sev_pts = 15 if _valid_severity(rep.get("severity")) else 0
        if sev_pts == 0:
            flags.append("missing_severity")

        desc = _safe_str(rep.get("description"))
        if len(desc) >= 25:
            desc_pts = 15
        elif len(desc) >= 10:
            desc_pts = 8
        else:
            desc_pts = 0
        if len(desc) < 15:
            flags.append("vague_description")

        photo_pts = 15 if bool(rep.get("has_photo")) else 0
        if photo_pts == 0:
            flags.append("no_photo")

        category = _safe_str(rep.get("category"))
        symptom = _safe_str(rep.get("symptom"))
        consistent = symptom in CONSISTENT_SYMPTOMS.get(category, set())
        consistency_pts = 10 if consistent else 0
        if consistency_pts == 0:
            flags.append("symptom_category_mismatch")

        # Corroboration: another non-duplicate report from a different reporter,
        # same incident_group, within 1.5 km and 24 hours.
        corroborated = False
        my_reporter = _safe_str(rep.get("reporter_id"))
        my_ts = parsed_ts[idx]
        my_group = groups[idx]
        if my_ts is not None and valid_locs[idx]:
            for other_idx in non_duplicate_indices:
                if other_idx == idx:
                    continue
                other_rep = safe_reports[other_idx]
                other_reporter = _safe_str(other_rep.get("reporter_id"))
                if not my_reporter or not other_reporter or other_reporter == my_reporter:
                    continue
                if groups[other_idx] != my_group:
                    continue
                hrs = hours_between(my_ts, parsed_ts[other_idx])
                if hrs is None or hrs > CORROBORATION_MAX_HOURS:
                    continue
                dist = distance_km(rep, other_rep)
                if dist is not None and dist <= CORROBORATION_MAX_DISTANCE_KM:
                    corroborated = True
                    break

        corrob_pts = 15 if corroborated else 0
        if corrob_pts == 0:
            flags.append("uncorroborated")

        if duplicate_of[idx] is not None:
            flags.append("duplicate")

        breakdown = {
            "location": loc_pts,
            "timestamp": ts_pts,
            "severity": sev_pts,
            "description": desc_pts,
            "photo": photo_pts,
            "symptom_consistency": consistency_pts,
            "corroboration": corrob_pts,
        }
        raw_total = sum(breakdown.values())
        final_score = (
            min(raw_total, DUPLICATE_SCORE_CAP)
            if duplicate_of[idx] is not None
            else raw_total
        )

        breakdowns.append(breakdown)
        scores.append(final_score)
        flags_list.append(flags)

    # Step 3: Contradiction rule (no_visible_issue vs water group within 1 km and 3 hours).
    for nvi_idx in range(n):
        if _safe_str(safe_reports[nvi_idx].get("symptom")) != "no_visible_issue":
            continue
        nvi_reporter = _safe_str(safe_reports[nvi_idx].get("reporter_id"))
        nvi_ts = parsed_ts[nvi_idx]
        if nvi_ts is None or not valid_locs[nvi_idx]:
            continue

        for water_idx in range(n):
            if water_idx == nvi_idx:
                continue
            if groups[water_idx] != "water":
                continue
            water_reporter = _safe_str(safe_reports[water_idx].get("reporter_id"))
            if not nvi_reporter or not water_reporter or water_reporter == nvi_reporter:
                continue
            hrs = hours_between(nvi_ts, parsed_ts[water_idx])
            if hrs is None or hrs > CONTRADICTION_MAX_HOURS:
                continue
            dist = distance_km(safe_reports[nvi_idx], safe_reports[water_idx])
            if dist is not None and dist <= CONTRADICTION_MAX_DISTANCE_KM:
                flags_list[water_idx].append(f"disputed_by:{report_ids[nvi_idx]}")
                flags_list[nvi_idx].append(f"disputes:{report_ids[water_idx]}")

    return [
        {
            "report_id": report_ids[idx],
            "quality_score": scores[idx],
            "flags": flags_list[idx],
            "duplicate_of": duplicate_of[idx],
            "score_breakdown": breakdowns[idx],
        }
        for idx in range(n)
    ]


if __name__ == "__main__":
    from analysis.demo_data import DEMO_REPORTS

    assessments = assess_reports(DEMO_REPORTS)
    print(f"{'ID':<6} {'Score':>5}  {'DupOf':<8} Flags")
    print("-" * 72)
    for item in assessments:
        dup = item["duplicate_of"] or "-"
        flags_str = ", ".join(item["flags"]) if item["flags"] else "-"
        print(f"{item['report_id']:<6} {item['quality_score']:>5}  {dup:<8} {flags_str}")
