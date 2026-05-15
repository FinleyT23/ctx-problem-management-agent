"""
agent/meaning.py — Meaning Layer

Answers: "What does this incident/service/ticket actually refer to?"

Loads incidents, tickets, and CMDB data. Enriches a trigger incident with:
- Full incident record
- Linked service metadata (regulated status, owner, tier)
- CMDB freshness warnings
- All correlated tickets
"""

import json
from pathlib import Path
from datetime import datetime, timezone

DATA_DIR = Path(__file__).parent.parent / "data"


def _load(filename: str) -> dict | list:
    with open(DATA_DIR / filename) as f:
        return json.load(f)


def resolve_incident(incident_id: str) -> dict:
    """
    Resolve an incident ID to its full record, enriched with CMDB service
    metadata and any directly linked tickets.

    Returns a dict with:
      - incident:       the raw incident record
      - services:       list of enriched service records for affected_services
      - cmdb_warnings:  list of stale/missing CMDB warnings
      - linked_tickets: tickets directly linked to this incident
      - confidence:     float 0-1 reflecting data quality (drops with stale CMDB)
    """
    incidents = _load("incidents.json")["incidents"]
    tickets = _load("tickets.json")["tickets"]
    cmdb = {s["id"]: s for s in _load("cmdb.json")["services"]}
    context = _load("context_layer.json")

    # --- find the incident ---
    incident = next((i for i in incidents if i["id"] == incident_id), None)
    if incident is None:
        return {
            "incident": None,
            "services": [],
            "cmdb_warnings": [f"Incident {incident_id} not found in data store."],
            "linked_tickets": [],
            "confidence": 0.0,
        }

    # --- enrich services ---
    enriched_services = []
    cmdb_warnings = []
    stale_threshold = context["stale_cmdb_threshold_days"]
    confidence = 1.0

    for svc_id in incident.get("affected_services", []):
        svc = cmdb.get(svc_id)
        if svc is None:
            cmdb_warnings.append(f"Service '{svc_id}' not found in CMDB.")
            confidence -= 0.1
        else:
            freshness = svc.get("cmdb_freshness_days", 999)
            if freshness > stale_threshold:
                msg = (
                    f"Service '{svc_id}' CMDB record is {freshness}d old "
                    f"(threshold: {stale_threshold}d). Dependency data may be unreliable."
                )
                cmdb_warnings.append(msg)
                # Penalty scales with how far over the threshold the record is.
                # At 2× threshold → -0.15; at 3× → -0.30; capped at -0.40 per service.
                ratio = freshness / stale_threshold
                penalty = min(0.40, round(0.10 * ratio, 2))
                confidence -= penalty
            enriched_services.append(svc)

    confidence = max(0.0, round(confidence, 2))

    # --- linked tickets ---
    linked = [t for t in tickets if t.get("linked_incident") == incident_id]

    return {
        "incident": incident,
        "services": enriched_services,
        "cmdb_warnings": cmdb_warnings,
        "linked_tickets": linked,
        "confidence": confidence,
    }
