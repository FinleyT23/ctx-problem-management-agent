"""
agent/history.py — History Layer

Answers: "Has this kind of problem occurred before? Who has solved it?"

Checks the historical problem registry for semantic matches to the current
context DNA. Also builds:
  - a chronological timeline of correlated events
  - a resolver leaderboard (who has resolved the most related tickets/incidents)
"""

import json
from pathlib import Path
from datetime import datetime, timezone
from collections import Counter

DATA_DIR = Path(__file__).parent.parent / "data"


def _load(filename: str) -> dict | list:
    with open(DATA_DIR / filename) as f:
        return json.load(f)


def _tag_overlap_score(tags_a: list[str], tags_b: list[str]) -> float:
    """
    Simple Jaccard-like overlap for matching context DNA against problem tags.
    Used here (not full semantic scoring) because historical problems already
    carry pre-distilled root-cause tags.
    """
    set_a, set_b = set(tags_a), set(tags_b)
    if not set_a or not set_b:
        return 0.0
    return round(len(set_a & set_b) / len(set_a | set_b), 4)


def find_precedents(context_dna: list[str], threshold: float = 0.15) -> list[dict]:
    """
    Match context DNA against historical problem records.

    Returns list of {problem, score} sorted descending. Uses a lower threshold
    than real-time correlation because historical tags are already compressed.
    """
    problems = _load("problems.json")["problems"]
    results = []
    for prb in problems:
        score = _tag_overlap_score(context_dna, prb.get("tags", []))
        if score >= threshold:
            results.append({"problem": prb, "score": score})
    results.sort(key=lambda x: x["score"], reverse=True)
    return results


def build_timeline(
    trigger_incident: dict,
    correlated_incidents: list[dict],
) -> list[dict]:
    """
    Build a chronological timeline of all events (trigger + correlated incidents).

    Returns list of {date, id, title, severity, resolved_by} sorted ascending.
    """
    all_events = [trigger_incident] + [e["incident"] for e in correlated_incidents]
    timeline = []
    for inc in all_events:
        created = inc.get("created_at", "")
        timeline.append(
            {
                "date": created,
                "id": inc["id"],
                "title": inc["title"],
                "severity": inc.get("severity", "unknown"),
                "resolved_by": inc.get("resolved_by", "unknown"),
            }
        )
    timeline.sort(key=lambda x: x["date"])
    return timeline


def resolver_leaderboard(
    trigger_incident: dict,
    correlated_incidents: list[dict],
    correlated_tickets: list[dict],
) -> list[dict]:
    """
    Count resolutions per person across correlated incidents and tickets.

    Returns list of {resolver, resolution_count} sorted descending.
    The top resolver is the suggested SME for the Problem Report.
    """
    counter: Counter = Counter()

    # Trigger incident
    resolver = trigger_incident.get("resolved_by")
    if resolver:
        counter[resolver] += 1

    # Correlated incidents
    for entry in correlated_incidents:
        r = entry["incident"].get("resolved_by")
        if r:
            counter[r] += 1

    # Correlated tickets
    for entry in correlated_tickets:
        r = entry["ticket"].get("resolved_by")
        if r:
            counter[r] += 1

    return [
        {"resolver": person, "resolution_count": count}
        for person, count in counter.most_common()
    ]
