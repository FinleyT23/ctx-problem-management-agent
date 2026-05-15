"""
agent/harness.py — Problem Management Agent Harness

The five-step reasoning loop:

  Step 1 — MEANING:      Resolve the trigger incident; enrich with CMDB metadata.
  Step 2 — CORRELATION:  Find semantically related incidents and tickets.
  Step 3 — HISTORY:      Match precedents; build timeline; identify top resolver.
  Step 4 — RULES:        Apply recurrence, regulatory, and confidence policies.
  Step 5 — REPORT:       Generate the Problem Report (or refuse with reason).

Each step appends to a trace list, giving full reasoning transparency.
The final output is {trace, decision} — mirroring the Change Management harness
structure so both agents can be composed in the same platform.
"""

from __future__ import annotations

from agent.meaning import resolve_incident
from agent.correlation import find_correlated
from agent.history import find_precedents, build_timeline, resolver_leaderboard
from agent.rules import check_recurrence, check_regulatory, check_confidence
from agent.hypotheses import generate_hypotheses
from agent.report import build_problem_report


def analyze(incident_id: str) -> dict:
    """
    Run the full Problem Management agent against a resolved incident.

    Returns:
        {
            "trace":    list of {step, action, result},
            "decision": {
                "classification": "PROBLEM_CREATED" | "NO_PROBLEM" | "REFUSED",
                "problem_report": dict | None,
                "reason": str,
            }
        }
    """
    trace = []

    # -----------------------------------------------------------------------
    # Step 1 — MEANING
    # -----------------------------------------------------------------------
    meaning_result = resolve_incident(incident_id)
    trace.append({
        "step": "1 / MEANING",
        "action": f"Resolve incident {incident_id} and enrich with CMDB metadata",
        "result": {
            "incident_found": meaning_result["incident"] is not None,
            "affected_services": [s["id"] for s in meaning_result["services"]],
            "cmdb_warnings": meaning_result["cmdb_warnings"],
            "linked_tickets": [t["id"] for t in meaning_result["linked_tickets"]],
            "data_confidence": meaning_result["confidence"],
        },
    })

    if meaning_result["incident"] is None:
        return {
            "trace": trace,
            "decision": {
                "classification": "REFUSED",
                "problem_report": None,
                "reason": f"Incident {incident_id} could not be resolved from the data store.",
            },
        }

    incident = meaning_result["incident"]

    # -----------------------------------------------------------------------
    # Step 2 — CORRELATION
    # -----------------------------------------------------------------------
    correlation_result = find_correlated(incident, exclude_id=incident_id)
    trace.append({
        "step": "2 / CORRELATION",
        "action": "Semantic correlation scan across incident and ticket history",
        "result": {
            "correlated_incidents": [
                {"id": e["incident"]["id"], "score": e["score"]}
                for e in correlation_result["correlated_incidents"]
            ],
            "correlated_tickets": [
                {"id": e["ticket"]["id"], "score": e["score"]}
                for e in correlation_result["correlated_tickets"]
            ],
            "context_dna_size": len(correlation_result["context_dna"]),
            "top_clusters": correlation_result["top_clusters"],
        },
    })

    # -----------------------------------------------------------------------
    # Step 3 — HISTORY
    # -----------------------------------------------------------------------
    precedents = find_precedents(correlation_result["context_dna"])
    timeline = build_timeline(incident, correlation_result["correlated_incidents"])
    leaderboard = resolver_leaderboard(
        incident,
        correlation_result["correlated_incidents"],
        correlation_result["correlated_tickets"],
    )
    trace.append({
        "step": "3 / HISTORY",
        "action": "Match precedents, build timeline, rank resolvers",
        "result": {
            "precedents": [
                {"id": p["problem"]["id"], "score": p["score"]} for p in precedents
            ],
            "timeline_events": len(timeline),
            "resolver_leaderboard": leaderboard[:3],
        },
    })

    # -----------------------------------------------------------------------
    # Step 4 — RULES
    # -----------------------------------------------------------------------
    recurrence = check_recurrence(
        correlation_result["correlated_incidents"],
        correlation_result["correlated_tickets"],
        precedents,
    )
    regulatory = check_regulatory(meaning_result["services"])
    confidence = check_confidence(
        meaning_result["confidence"],
        meaning_result["cmdb_warnings"],
    )
    trace.append({
        "step": "4 / RULES",
        "action": "Apply recurrence threshold, regulatory override, and confidence gate",
        "result": {
            "recurrence": recurrence,
            "regulatory": regulatory,
            "confidence_gate": confidence,
        },
    })

    # -----------------------------------------------------------------------
    # Confidence gate — refuse if data quality too low
    # -----------------------------------------------------------------------
    if not confidence["pass"]:
        return {
            "trace": trace,
            "decision": {
                "classification": "REFUSED",
                "problem_report": None,
                "reason": confidence["reason"],
            },
        }

    # -----------------------------------------------------------------------
    # Recurrence gate — no problem if evidence insufficient
    # -----------------------------------------------------------------------
    if not recurrence["triggered"]:
        return {
            "trace": trace,
            "decision": {
                "classification": "NO_PROBLEM",
                "problem_report": None,
                "reason": recurrence["reason"],
            },
        }

    # -----------------------------------------------------------------------
    # Step 5 — REPORT
    # -----------------------------------------------------------------------
    hypotheses = generate_hypotheses(
        correlation_result["top_clusters"],
        correlation_result["correlated_incidents"],
    )
    report = build_problem_report(
        trigger_incident=incident,
        services=meaning_result["services"],
        cmdb_warnings=meaning_result["cmdb_warnings"],
        linked_tickets=meaning_result["linked_tickets"],
        correlated_incidents=correlation_result["correlated_incidents"],
        correlated_tickets=correlation_result["correlated_tickets"],
        context_dna=correlation_result["context_dna"],
        top_clusters=correlation_result["top_clusters"],
        timeline=timeline,
        precedents=precedents,
        resolver_leaderboard=leaderboard,
        hypotheses=hypotheses,
        recurrence_rule=recurrence,
        regulatory_rule=regulatory,
        confidence_check=confidence,
    )
    trace.append({
        "step": "5 / REPORT",
        "action": "Assemble Problem Report",
        "result": {
            "problem_id": report["problem_id"],
            "classification": report["summary"]["classification"],
            "suggested_sme": report["suggested_sme"]["resolver"],
            "regulatory_flag": report["regulatory_flag"] is not None,
        },
    })

    return {
        "trace": trace,
        "decision": {
            "classification": "PROBLEM_CREATED",
            "problem_report": report,
            "reason": recurrence["reason"],
        },
    }
