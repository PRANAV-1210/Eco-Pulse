"""Synthetic scenario backtest for EcoPulse screening and candidate ranking.

OWNER: Gourav - intelligence engine, Python standard library only.
All scenarios generated here are completely synthetic and run against the
configured Demo Creek waterway to inspect screening logic behavior.
"""

from __future__ import annotations

from datetime import datetime, timedelta
import math
import random

from analysis.engine import reconstruct_incident
from analysis.waterway import NODES, channel_distance_km, downstream_chain

SYMPTOMS = ("discoloration", "foam", "fish_death", "foul_odor")
NUM_SCENARIOS = 50
EASY_SEED = 42
HARD_SEED = 7
JUNCTION_DOWNSTREAM_NODES = ("N4", "N5", "N6")


def _jitter_coords(
    lat: float, lon: float, min_km: float, max_km: float, rng: random.Random
) -> tuple[float, float]:
    """Offset a coordinate by a random bearing and distance in [min_km, max_km]."""
    dist_km = rng.uniform(min_km, max_km)
    angle = rng.uniform(0.0, 2.0 * math.pi)
    dlat = (dist_km * math.cos(angle)) / 111.32
    dlon = (dist_km * math.sin(angle)) / (111.32 * math.cos(math.radians(lat)))
    return round(lat + dlat, 6), round(lon + dlon, 6)


def generate_scenario(
    scenario_idx: int, rng: random.Random
) -> tuple[str, list[dict]]:
    """Generate one synthetic waterway incident scenario with noise and decoys."""
    candidate_ids = sorted(
        nid for nid, node in NODES.items() if node.get("candidate")
    )
    true_source = rng.choice(candidate_ids)
    chain = downstream_chain(true_source)

    base_ts = datetime(2026, 12, 15, 7, 0, 0) + timedelta(days=scenario_idx)
    n_reports = rng.randint(6, 10)

    reports: list[dict] = []
    # Cover downstream nodes so reports span the channel, then sample remaining.
    selected_nodes: list[str] = []
    if n_reports >= len(chain):
        selected_nodes.extend(chain)
        for _ in range(n_reports - len(chain)):
            selected_nodes.append(rng.choice(chain))
    else:
        selected_nodes.extend(rng.sample(chain, n_reports))

    for i, node_id in enumerate(selected_nodes, start=1):
        node = NODES[node_id]
        lat, lon = _jitter_coords(node["lat"], node["lon"], 0.05, 0.30, rng)
        ch_dist = channel_distance_km(true_source, node_id) or 0.0
        # Timestamps increase with channel distance from the true source.
        offset_hours = ch_dist * 1.5 + rng.uniform(0.05, 0.45)
        ts = base_ts + timedelta(hours=offset_hours)
        symptom = rng.choice(SYMPTOMS)
        category = "wildlife_death" if symptom == "fish_death" else "water_pollution"
        severity = rng.randint(2, 5)
        reports.append(
            {
                "id": f"S{scenario_idx:02d}-R{i:02d}",
                "reporter_id": f"syn-rep-{scenario_idx:02d}-{i:02d}",
                "lat": lat,
                "lon": lon,
                "timestamp": ts.isoformat(timespec="seconds"),
                "category": category,
                "symptom": symptom,
                "severity": severity,
                "description": (
                    f"[Synthetic] Suspected {symptom} observed near {node['name']}."
                ),
                "has_photo": rng.choice([True, True, False]),
            }
        )

    # Optional duplicate (0 or 1): same reporter, same place, within 1 hour.
    if rng.choice([0, 1]) == 1 and reports:
        orig = rng.choice(reports)
        orig_ts = datetime.fromisoformat(orig["timestamp"])
        dup_lat, dup_lon = _jitter_coords(orig["lat"], orig["lon"], 0.01, 0.04, rng)
        dup_ts = orig_ts + timedelta(minutes=rng.randint(10, 50))
        reports.append(
            {
                "id": f"S{scenario_idx:02d}-DUP",
                "reporter_id": orig["reporter_id"],
                "lat": dup_lat,
                "lon": dup_lon,
                "timestamp": dup_ts.isoformat(timespec="seconds"),
                "category": orig["category"],
                "symptom": orig["symptom"],
                "severity": orig["severity"],
                "description": f"[Synthetic duplicate] Repeat report: {orig['description']}",
                "has_photo": orig["has_photo"],
            }
        )

    # Noise: 1 to 2 far-away decoy reports.
    n_decoys = rng.randint(1, 2)
    decoy_types = [
        ("illegal_dumping", "dumping"),
        ("air_pollution", "smoke"),
        ("deforestation", "tree_felling"),
    ]
    for d_idx in range(1, n_decoys + 1):
        d_lat, d_lon = _jitter_coords(17.50, 78.31, 6.0, 14.0, rng)
        d_cat, d_sym = rng.choice(decoy_types)
        d_ts = base_ts + timedelta(hours=rng.uniform(1.0, 10.0))
        reports.append(
            {
                "id": f"S{scenario_idx:02d}-DEC{d_idx}",
                "reporter_id": f"syn-decoy-{scenario_idx:02d}-{d_idx}",
                "lat": d_lat,
                "lon": d_lon,
                "timestamp": d_ts.isoformat(timespec="seconds"),
                "category": d_cat,
                "symptom": d_sym,
                "severity": rng.randint(1, 4),
                "description": f"[Synthetic decoy] Far-away {d_sym} report unrelated to creek.",
                "has_photo": rng.choice([True, False]),
            }
        )

    # In 30% of scenarios, add one upstream contradicting report near N1.
    if rng.random() < 0.30:
        n1 = NODES["N1"]
        u_lat, u_lon = _jitter_coords(n1["lat"], n1["lon"], 0.05, 0.25, rng)
        u_ts = base_ts + timedelta(hours=rng.uniform(0.2, 1.5))
        reports.append(
            {
                "id": f"S{scenario_idx:02d}-UP",
                "reporter_id": f"syn-up-{scenario_idx:02d}",
                "lat": u_lat,
                "lon": u_lon,
                "timestamp": u_ts.isoformat(timespec="seconds"),
                "category": "water_pollution",
                "symptom": "discoloration",
                "severity": 2,
                "description": "[Synthetic upstream] Mild cloudiness noted near Hill Spring.",
                "has_photo": False,
            }
        )

    return true_source, reports


def generate_hard_scenario(
    scenario_idx: int, rng: random.Random
) -> tuple[str, list[dict]]:
    """Generate a noisy synthetic scenario with branch errors, timing jitter, and disputes."""
    candidate_ids = sorted(
        nid for nid, node in NODES.items() if node.get("candidate")
    )
    true_source = rng.choice(candidate_ids)
    chain = downstream_chain(true_source)

    base_ts = datetime(2026, 12, 15, 7, 0, 0) + timedelta(days=scenario_idx)
    n_reports = rng.randint(3, 5)

    # In 40% of scenarios, no report is closer than the first downstream junction (N4).
    if rng.random() < 0.40:
        allowed_nodes = [nid for nid in chain if nid in JUNCTION_DOWNSTREAM_NODES]
    else:
        allowed_nodes = list(chain)

    selected_nodes = [rng.choice(allowed_nodes) for _ in range(n_reports)]

    # Build a reporter pool where some reporters are reused across 2 reports.
    reports: list[dict] = []
    reporter_pool = [f"hard-rep-{scenario_idx:02d}-{k}" for k in range(1, n_reports + 1)]
    if len(reporter_pool) >= 3:
        # Reuse the first reporter on one additional report so distinct count drops.
        reporter_pool[-1] = reporter_pool[0]

    for i, node_id in enumerate(selected_nodes, start=1):
        node = NODES[node_id]
        lat, lon = _jitter_coords(node["lat"], node["lon"], 0.05, 0.30, rng)
        ch_dist = channel_distance_km(true_source, node_id) or 0.0
        # Jitter timestamps by +/- 4 hours so order sometimes disagrees with flow.
        offset_hours = ch_dist * 1.5 + rng.uniform(-4.0, 4.0)
        ts = base_ts + timedelta(hours=offset_hours)
        symptom = rng.choice(SYMPTOMS)
        category = "wildlife_death" if symptom == "fish_death" else "water_pollution"
        reports.append(
            {
                "id": f"H{scenario_idx:02d}-R{i:02d}",
                "reporter_id": reporter_pool[i - 1],
                "lat": lat,
                "lon": lon,
                "timestamp": ts.isoformat(timespec="seconds"),
                "category": category,
                "symptom": symptom,
                "severity": rng.randint(2, 5),
                "description": (
                    f"[Synthetic hard] Suspected {symptom} observed near {node['name']}."
                ),
                "has_photo": rng.choice([True, False]),
            }
        )

    # 2 to 3 reports mislocated onto the wrong branch.
    wrong_branch_nodes = ["T1"] if true_source in ("N2", "N3") else ["N2", "N3"]
    n_mislocated = rng.randint(2, 3)
    for m_idx in range(1, n_mislocated + 1):
        wb_id = rng.choice(wrong_branch_nodes)
        wb_node = NODES[wb_id]
        m_lat, m_lon = _jitter_coords(wb_node["lat"], wb_node["lon"], 0.05, 0.30, rng)
        m_ts = base_ts + timedelta(hours=rng.uniform(-2.0, 6.0))
        m_sym = rng.choice(SYMPTOMS)
        m_cat = "wildlife_death" if m_sym == "fish_death" else "water_pollution"
        # Reuse a reporter from the main set on the first mislocated report sometimes.
        rep_id = (
            reporter_pool[1]
            if (m_idx == 1 and len(reporter_pool) > 1 and rng.random() < 0.5)
            else f"hard-wb-{scenario_idx:02d}-{m_idx}"
        )
        reports.append(
            {
                "id": f"H{scenario_idx:02d}-WB{m_idx}",
                "reporter_id": rep_id,
                "lat": m_lat,
                "lon": m_lon,
                "timestamp": m_ts.isoformat(timespec="seconds"),
                "category": m_cat,
                "symptom": m_sym,
                "severity": rng.randint(2, 4),
                "description": (
                    f"[Synthetic hard wrong-branch] Suspected {m_sym} near {wb_node['name']}."
                ),
                "has_photo": rng.choice([True, False]),
            }
        )

    # 1 to 2 no_visible_issue reports near the true source.
    n_disputes = rng.randint(1, 2)
    src_node = NODES[true_source]
    for d_idx in range(1, n_disputes + 1):
        d_lat, d_lon = _jitter_coords(src_node["lat"], src_node["lon"], 0.05, 0.30, rng)
        d_ts = base_ts + timedelta(hours=rng.uniform(0.0, 3.0))
        reports.append(
            {
                "id": f"H{scenario_idx:02d}-NVI{d_idx}",
                "reporter_id": f"hard-nvi-{scenario_idx:02d}-{d_idx}",
                "lat": d_lat,
                "lon": d_lon,
                "timestamp": d_ts.isoformat(timespec="seconds"),
                "category": "water_pollution",
                "symptom": "no_visible_issue",
                "severity": 1,
                "description": (
                    f"[Synthetic hard dispute] Water looked clear near {src_node['name']}."
                ),
                "has_photo": False,
            }
        )

    # In 60% of scenarios, add one upstream contradicting report near N1.
    if rng.random() < 0.60:
        n1 = NODES["N1"]
        u_lat, u_lon = _jitter_coords(n1["lat"], n1["lon"], 0.05, 0.25, rng)
        u_ts = base_ts + timedelta(hours=rng.uniform(0.2, 1.5))
        reports.append(
            {
                "id": f"H{scenario_idx:02d}-UP",
                "reporter_id": f"hard-up-{scenario_idx:02d}",
                "lat": u_lat,
                "lon": u_lon,
                "timestamp": u_ts.isoformat(timespec="seconds"),
                "category": "water_pollution",
                "symptom": "discoloration",
                "severity": 2,
                "description": "[Synthetic hard upstream] Cloudy water noted near Hill Spring.",
                "has_photo": False,
            }
        )

    return true_source, reports


def run_backtest(
    generator=generate_scenario,
    num_scenarios: int = NUM_SCENARIOS,
    seed: int = EASY_SEED,
) -> dict:
    """Run synthetic backtest scenarios and aggregate accuracy metrics."""
    rng = random.Random(seed)
    total = 0
    clusters_found = 0
    top1_hits = 0
    top3_hits = 0
    per_source: dict[str, dict[str, int]] = {}

    for idx in range(1, num_scenarios + 1):
        true_source, reports = generator(idx, rng)
        result = reconstruct_incident(reports)

        stats = per_source.setdefault(
            true_source, {"total": 0, "cluster_found": 0, "top1": 0, "top3": 0}
        )
        total += 1
        stats["total"] += 1

        has_cluster = len(result.get("clusters") or []) > 0
        if has_cluster:
            clusters_found += 1
            stats["cluster_found"] += 1

        candidates = result.get("candidates") or []
        if candidates and candidates[0].get("node_id") == true_source:
            top1_hits += 1
            stats["top1"] += 1

        top3_ids = [c.get("node_id") for c in candidates[:3]]
        if true_source in top3_ids:
            top3_hits += 1
            stats["top3"] += 1

    return {
        "total": total,
        "clusters_found": clusters_found,
        "top1_hits": top1_hits,
        "top3_hits": top3_hits,
        "per_source": per_source,
    }


def _print_summary(label: str, summary: dict) -> None:
    """Print metrics and per-source breakdown for a labeled backtest suite."""
    total = summary["total"]
    cf = summary["clusters_found"]
    t1 = summary["top1_hits"]
    t3 = summary["top3_hits"]

    print(f"\n=== {label} ({total} scenarios) ===")
    print(f"Cluster-found rate: {cf}/{total} ({round(100.0 * cf / total, 1)}%)")
    print(f"Top-1 accuracy:     {t1}/{total} ({round(100.0 * t1 / total, 1)}%)")
    print(f"Top-3 accuracy:     {t3}/{total} ({round(100.0 * t3 / total, 1)}%)")
    print("Per-true-source breakdown:")
    for src_id in sorted(summary["per_source"]):
        s = summary["per_source"][src_id]
        n = s["total"]
        print(
            f"  {src_id} ({NODES[src_id]['name']}): "
            f"scenarios={n}, "
            f"cluster_found={s['cluster_found']}/{n} ({round(100.0 * s['cluster_found'] / n, 1)}%), "
            f"top1={s['top1']}/{n} ({round(100.0 * s['top1'] / n, 1)}%), "
            f"top3={s['top3']}/{n} ({round(100.0 * s['top3'] / n, 1)}%)"
        )


if __name__ == "__main__":
    print(
        "SYNTHETIC BACKTEST: generated by the team on the same configured waterway; "
        "it shows screening logic behavior, not real-world accuracy."
    )
    easy_summary = run_backtest(generate_scenario, NUM_SCENARIOS, EASY_SEED)
    hard_summary = run_backtest(generate_hard_scenario, NUM_SCENARIOS, HARD_SEED)
    _print_summary("EASY", easy_summary)
    _print_summary("HARD", hard_summary)
