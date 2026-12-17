"""Synthetic waterway network topology and distance helpers for EcoPulse.

OWNER: Gourav - intelligence engine, Python standard library only.
Note: All coordinates and node definitions below are fictional/synthetic
approximations for investigation-lead screening, not real hydrological models.
"""

from __future__ import annotations

import math

WATERWAY_NAME = "Demo Creek (fictional, configured by team)"

NODES: dict[str, dict] = {
    "N1": {
        "name": "Hill Spring (upstream reference)",
        "lat": 17.5200,
        "lon": 78.3000,
        "kind": "spring",
        "candidate": False,
        "downstream": "N2",
    },
    "N2": {
        "name": "Tannery Drain Junction",
        "lat": 17.5120,
        "lon": 78.3060,
        "kind": "industrial_drain",
        "candidate": True,
        "downstream": "N3",
    },
    "N3": {
        "name": "Market Outfall",
        "lat": 17.5040,
        "lon": 78.3130,
        "kind": "outfall",
        "candidate": True,
        "downstream": "N4",
    },
    "T1": {
        "name": "Brick Kiln Drain",
        "lat": 17.4995,
        "lon": 78.3105,
        "kind": "industrial_drain",
        "candidate": True,
        "downstream": "N4",
    },
    "N4": {
        "name": "Bridge Point",
        "lat": 17.4950,
        "lon": 78.3190,
        "kind": "junction",
        "candidate": False,
        "downstream": "N5",
    },
    "N5": {
        "name": "Lake Inlet",
        "lat": 17.4860,
        "lon": 78.3260,
        "kind": "inlet",
        "candidate": False,
        "downstream": "N6",
    },
    "N6": {
        "name": "Lake Shore",
        "lat": 17.4790,
        "lon": 78.3340,
        "kind": "lake",
        "candidate": False,
        "downstream": None,
    },
}

_EARTH_RADIUS_KM = 6371.0


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Compute great-circle distance in kilometers between two lat/lon points."""
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)

    a = (
        math.sin(dphi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2.0) ** 2
    )
    return 2.0 * _EARTH_RADIUS_KM * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))


def downstream_chain(node_id: str) -> list[str]:
    """Return ordered node IDs from node_id downstream to the end of the waterway."""
    if node_id not in NODES:
        return []
    chain: list[str] = []
    seen: set[str] = set()
    curr: str | None = node_id
    while curr is not None and curr in NODES and curr not in seen:
        chain.append(curr)
        seen.add(curr)
        curr = NODES[curr]["downstream"]
    return chain


def channel_distance_km(src: str, dst: str) -> float | None:
    """Return channel distance in km from src to dst, 0.0 if equal, or None if not downstream."""
    if src not in NODES or dst not in NODES:
        return None
    if src == dst:
        return 0.0

    chain = downstream_chain(src)
    if dst not in chain:
        return None

    total = 0.0
    for idx in range(len(chain) - 1):
        u_id = chain[idx]
        v_id = chain[idx + 1]
        u = NODES[u_id]
        v = NODES[v_id]
        total += haversine_km(u["lat"], u["lon"], v["lat"], v["lon"])
        if v_id == dst:
            return total
    return None


def nearest_node(lat: float, lon: float) -> tuple[str, float]:
    """Return (node_id, distance_km) for the waterway node closest to (lat, lon)."""
    best_id = ""
    best_dist = float("inf")
    for node_id, node in NODES.items():
        dist = haversine_km(lat, lon, node["lat"], node["lon"])
        if dist < best_dist:
            best_dist = dist
            best_id = node_id
    return best_id, best_dist


if __name__ == "__main__":
    print(f"Waterway: {WATERWAY_NAME}")
    for node_id, node in NODES.items():
        print(
            f"  {node_id}: {node['name']} -> downstream={node['downstream']} "
            f"(candidate={node['candidate']})"
        )

    n2_n6 = channel_distance_km("N2", "N6")
    t1_n6 = channel_distance_km("T1", "N6")
    n6_n2 = channel_distance_km("N6", "N2")
    nearest = nearest_node(17.5030, 78.3140)

    print(f"N2->N6 km: {round(n2_n6, 2) if n2_n6 is not None else None}")
    print(f"T1->N6 km: {round(t1_n6, 2) if t1_n6 is not None else None}")
    print(f"N6->N2 distance: {n6_n2}")
    print(f"nearest_node(17.5030, 78.3140): {nearest}")
