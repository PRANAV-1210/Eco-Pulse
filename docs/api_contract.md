# EcoPulse API & Data Contract

This document is the source of truth for all data shapes and API routes across `analysis/`, `backend/`, and `frontend/`.

---

## 1. `REPORT` Object

| Field | Type | Constraints / Allowed Values |
|---|---|---|
| `id` | `str` | Unique report identifier |
| `reporter_id` | `str` | Identifier for the submitter (or anonymous token) |
| `lat` | `float` | Latitude in decimal degrees |
| `lon` | `float` | Longitude in decimal degrees |
| `timestamp` | `str` | ISO-8601 timestamp string (e.g. `"2026-12-17T10:30:00Z"`) |
| `category` | `str` | `water_pollution` \| `illegal_dumping` \| `deforestation` \| `wildlife_death` \| `air_pollution` |
| `symptom` | `str` | `discoloration` \| `foam` \| `fish_death` \| `foul_odor` \| `dumping` \| `smoke` \| `tree_felling` \| `no_visible_issue` |
| `severity` | `int \| null` | Integer `1` to `5`, or `null` |
| `description` | `str` | Free-text report description |
| `has_photo` | `bool` | Whether a photo was attached |

---

## 2. `ENGINE RESULT` (JSON-serializable)

Returned by `analysis.engine.reconstruct_incident(reports)` and `POST /api/reconstruct`:

```json
{
  "engine_version": "0.1.0",
  "assumptions": ["..."],
  "report_assessments": [
    {
      "report_id": "rep-001",
      "quality_score": 0,
      "flags": [],
      "duplicate_of": null
    }
  ],
  "clusters": [
    {
      "cluster_id": "clu-001",
      "report_ids": ["rep-001"],
      "category_group": "water_pollution",
      "start": "2026-12-17T10:00:00Z",
      "end": "2026-12-17T11:00:00Z",
      "hotspot": { "lat": 0.0, "lon": 0.0 },
      "timeline": [
        {
          "report_id": "rep-001",
          "timestamp": "2026-12-17T10:00:00Z",
          "summary": "..."
        }
      ],
      "why_connected": ["..."]
    }
  ],
  "unclustered": [
    {
      "report_id": "rep-002",
      "reason": "..."
    }
  ],
  "candidates": [
    {
      "node_id": "node-1",
      "name": "Candidate Node",
      "lat": 0.0,
      "lon": 0.0,
      "score": 0,
      "explained_report_ids": [],
      "contradicting_report_ids": [],
      "reasons": ["..."]
    }
  ],
  "priority": {
    "score": 0,
    "level": "Low",
    "factors": [
      {
        "name": "...",
        "points": 0,
        "explanation": "..."
      }
    ]
  },
  "exposure": {
    "downstream_node_ids": [],
    "assumptions": ["..."]
  },
  "warnings": ["..."]
}
```

Field notes:
- `report_assessments[*].quality_score`: `0`–`100`
- `report_assessments[*].duplicate_of`: `str` report ID or `null`
- `candidates[*].score`: `0`–`100`
- `priority.score`: `0`–`100`
- `priority.level`: `"Low"` | `"Medium"` | `"High"` | `"Critical"`

---

## 3. API Routes

### HTML Pages
- `GET /` — Serves the citizen report form and map (`frontend/templates/index.html`).
- `GET /desk` — Serves the investigator desk (`frontend/templates/desk.html`).

### JSON Endpoints
- `GET /api/reports` — Returns a JSON array of all stored `REPORT` objects.
- `POST /api/reports` — Validates and stores a new `REPORT` object in SQLite; returns HTTP `201` with the stored `REPORT` object.
- `POST /api/demo/seed` — Loads synthetic demo reports from `analysis.demo_data.DEMO_REPORTS` if that module exists, otherwise inserts 3 hardcoded synthetic placeholder reports. Returns HTTP `201` with `{"seeded": <count>, "synthetic": true, "reports": [...]}`.
- `POST /api/reconstruct` — Runs `analysis.engine.reconstruct_incident` on all stored reports and returns the `ENGINE RESULT` JSON unchanged.
- `GET /api/waterway` — Returns a JSON array of nodes from `analysis.waterway.NODES` if that module exists, otherwise `[]`.
