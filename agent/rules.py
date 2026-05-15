"""
agent/rules.py — Rules Layer

Answers: "What policies apply to these facts? Should a Problem Record be created?"

Applies three rule sets:
  1. Recurrence Rule   — is there enough correlated evidence to open a problem?
  2. Regulatory Rule   — does this touch regulated services (PCI-DSS / DORA)?
  3. Confidence Gate   — is data quality sufficient to act, or should we refuse?

Each rule returns a structured verdict used by the harness.
"""

from __future__ import annotations

import json
from pathlib import Path

DATA_DIR = Path(__file__).parent.parent / "data"


def _load(filename: str):
    with open(DATA_DIR / filename) as f:
        return json.load(f)


# ---------------------------------------------------------------------------
# Rule 1: Recurrence / Volume Threshold
# ---------------------------------------------------------------------------

# A problem record is warranted if:
#   - There are 2+ correlated incidents, OR
#   - There are 4+ correlated tickets (even if only one prior incident), OR
#   - There is a historical precedent match with score >= 0.20
RECURRENCE_INCIDENT_THRESHOLD = 2
RECURRENCE_TICKET_THRESHOLD = 4
PRECEDENT_SCORE_THRESHOLD = 0.20


def check_recurrence(
    correlated_incidents: list[dict],
    correlated_tickets: list[dict],
    precedents: list[dict],
) -> dict:
    """
    Returns: {triggered: bool, reason: str, evidence_count: int}
    """
    inc_count = len(correlated_incidents)
    tkt_count = len(correlated_tickets)
    top_precedent_score = precedents[0]["score"] if precedents else 0.0

    if inc_count >= RECURRENCE_INCIDENT_THRESHOLD:
        return {
            "triggered": True,
            "reason": f"{inc_count} correlated incident(s) exceed recurrence threshold ({RECURRENCE_INCIDENT_THRESHOLD}).",
            "evidence_count": inc_count + tkt_count,
        }
    if tkt_count >= RECURRENCE_TICKET_THRESHOLD:
        return {
            "triggered": True,
            "reason": f"{tkt_count} correlated ticket(s) exceed volume threshold ({RECURRENCE_TICKET_THRESHOLD}).",
            "evidence_count": inc_count + tkt_count,
        }
    if top_precedent_score >= PRECEDENT_SCORE_THRESHOLD:
        return {
            "triggered": True,
            "reason": f"Historical precedent match (score {top_precedent_score:.0%}) meets threshold.",
            "evidence_count": inc_count + tkt_count,
        }

    return {
        "triggered": False,
        "reason": (
            f"Insufficient recurrence evidence: {inc_count} incident(s), "
            f"{tkt_count} ticket(s), best precedent {top_precedent_score:.0%}."
        ),
        "evidence_count": inc_count + tkt_count,
    }


# ---------------------------------------------------------------------------
# Rule 2: Regulatory Override
# ---------------------------------------------------------------------------

def check_regulatory(services: list[dict]) -> dict:
    """
    Returns: {regulated: bool, regulations: list[str], services: list[str], note: str}
    """
    regulated = [s for s in services if s.get("regulated")]
    if not regulated:
        return {"regulated": False, "regulations": [], "services": [], "note": "No regulated services involved."}

    regs = list({s.get("regulation", "UNKNOWN") for s in regulated})
    svc_names = [s["name"] for s in regulated]
    return {
        "regulated": True,
        "regulations": regs,
        "services": svc_names,
        "note": (
            f"Regulated services detected ({', '.join(regs)}). "
            "Problem Report must include human review before close. "
            "Agent cannot certify Due Diligence — an accountable human must sign off."
        ),
    }


# ---------------------------------------------------------------------------
# Rule 3: Confidence Gate
# ---------------------------------------------------------------------------

CONFIDENCE_REFUSE_THRESHOLD = 0.75  # below this → refuse to act
# Note: this is data-quality confidence (CMDB freshness), not semantic score.


def check_confidence(confidence: float, cmdb_warnings: list[str]) -> dict:
    """
    Returns: {pass: bool, confidence: float, reason: str}
    """
    if confidence < CONFIDENCE_REFUSE_THRESHOLD:
        return {
            "pass": False,
            "confidence": confidence,
            "reason": (
                f"Data quality confidence ({confidence:.0%}) is below the action threshold "
                f"({CONFIDENCE_REFUSE_THRESHOLD:.0%}). "
                f"CMDB warnings: {cmdb_warnings}. "
                "Problem Record will NOT be created. A human must validate data quality first."
            ),
        }
    return {
        "pass": True,
        "confidence": confidence,
        "reason": f"Data quality confidence ({confidence:.0%}) meets threshold. Safe to proceed.",
    }
