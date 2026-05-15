"""
agent/report.py — Problem Report Builder

Assembles the final Problem Report from all layer outputs.

The report is the agent's stopping point as defined in the spec. It is a
structured dict that can be serialised to JSON, rendered to a template, or
sent to a ticketing system. It does NOT take any action itself.
"""

from __future__ import annotations
import json
from datetime import datetime, timezone


def _impact_radius(
    trigger_incident: dict,
    correlated_incidents: list[dict],
    services: list[dict],
) -> dict:
    """
    Compute the impact radius: unique affected services and estimated user count.
    """
    all_services: set[str] = set(trigger_incident.get("affected_services", []))
    total_users: int = trigger_incident.get("affected_users", 0)

    for entry in correlated_incidents:
        inc = entry["incident"]
        all_services |= set(inc.get("affected_services", []))
        total_users += inc.get("affected_users", 0)

    # Map service IDs to display names where available
    name_map = {s["id"]: s["name"] for s in services}
    named_services = [name_map.get(sid, sid) for sid in sorted(all_services)]

    return {
        "affected_services": named_services,
        "estimated_total_users_impacted": total_users,
    }


def build_problem_report(
    trigger_incident: dict,
    services: list[dict],
    cmdb_warnings: list[str],
    linked_tickets: list[dict],
    correlated_incidents: list[dict],
    correlated_tickets: list[dict],
    context_dna: list[str],
    top_clusters: list[dict],
    timeline: list[dict],
    precedents: list[dict],
    resolver_leaderboard: list[dict],
    hypotheses: dict,
    recurrence_rule: dict,
    regulatory_rule: dict,
    confidence_check: dict,
) -> dict:
    """
    Assemble the complete Problem Report.

    Returns a structured dict representing PRB-YYYY-XXXX.
    """
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    year = datetime.now(timezone.utc).strftime("%Y")

    # Problem ID derived from trigger incident ID for traceability
    trigger_id = trigger_incident["id"]
    suffix = trigger_id.replace("INC-", "").zfill(4)
    problem_id = f"PRB-{year}-{suffix}"

    # Impact radius
    impact = _impact_radius(trigger_incident, correlated_incidents, services)

    # Suggested SME
    suggested_sme = resolver_leaderboard[0]["resolver"] if resolver_leaderboard else "Unknown"
    sme_count = resolver_leaderboard[0]["resolution_count"] if resolver_leaderboard else 0

    # Best precedent
    best_precedent = precedents[0] if precedents else None

    # All correlated ticket IDs
    all_ticket_ids = (
        [t["id"] for t in linked_tickets]
        + [e["ticket"]["id"] for e in correlated_tickets]
    )

    # Regulatory note
    regulatory_note = regulatory_rule["note"] if regulatory_rule["regulated"] else None

    report = {
        "problem_id": problem_id,
        "generated_at": now,
        "trigger_incident": trigger_id,
        "summary": {
            "title": f"Recurring Pattern: {trigger_incident['title']}",
            "semantic_match_score": (
                f"{correlated_incidents[0]['score']:.0%}"
                if correlated_incidents
                else "N/A"
            ),
            "classification": "RECURRING" if recurrence_rule["triggered"] else "UNIQUE",
            "confidence": confidence_check["confidence"],
        },
        "trigger": {
            "incident": trigger_id,
            "title": trigger_incident["title"],
            "severity": trigger_incident.get("severity"),
            "resolved_at": trigger_incident.get("resolved_at"),
            "correlated_incidents": [
                {"id": e["incident"]["id"], "score": e["score"]}
                for e in correlated_incidents
            ],
            "correlated_tickets": all_ticket_ids,
            "evidence_count": recurrence_rule["evidence_count"],
        },
        "context_dna": context_dna,
        "top_semantic_clusters": [c["name"] for c in top_clusters],
        "timeline": timeline,
        "historical_precedent": (
            {
                "problem_id": best_precedent["problem"]["id"],
                "title": best_precedent["problem"]["title"],
                "score": best_precedent["score"],
                "resolved_at": best_precedent["problem"].get("resolved_at"),
                "note": (
                    "Previous resolution may have been a temporary fix that has reached "
                    "capacity limits or was overwritten."
                ),
            }
            if best_precedent
            else None
        ),
        "impact_radius": impact,
        "hypotheses": {
            "primary": hypotheses["primary"],
            "secondary": hypotheses["secondary"],
            "driving_cluster": hypotheses.get("driving_cluster"),
        },
        "suggested_sme": {
            "resolver": suggested_sme,
            "resolution_count": sme_count,
            "rationale": (
                f"{suggested_sme} has resolved {sme_count} ticket(s)/incident(s) "
                "related to this context and carries the most relevant domain knowledge."
            ),
        },
        "regulatory_flag": regulatory_note,
        "cmdb_warnings": cmdb_warnings,
        "recurrence_rule": recurrence_rule,
        "agent_limitations": (
            "This report was generated by an automated agent. "
            "Hypotheses require human validation. "
            "The agent cannot accept accountability for regulatory decisions. "
            "A named human must review and sign off before this record is closed."
        ),
    }

    return report
