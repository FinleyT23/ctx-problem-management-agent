"""
agent/correlation.py — Correlation Layer

Answers: "What other incidents and tickets are semantically related to this one?"

Uses the context_layer clusters (not just keyword matching) to score similarity
between the trigger incident's tags and every other incident/ticket in history.

This is the core of the "Context Layer Management" design from the spec:
tags are mapped to shared semantic clusters, and overlap in cluster membership
drives correlation score rather than raw string equality.
"""

import json
from pathlib import Path
from datetime import datetime, timezone

DATA_DIR = Path(__file__).parent.parent / "data"


def _load(filename: str) -> dict | list:
    with open(DATA_DIR / filename) as f:
        return json.load(f)


def _tag_to_clusters(tags: list[str], clusters: list[dict]) -> dict[str, float]:
    """
    Maps a list of tags to a dict of {cluster_id: weight} for any cluster
    that contains at least one matching tag.
    """
    membership: dict[str, float] = {}
    for cluster in clusters:
        hits = set(tags) & set(cluster["tags"])
        if hits:
            membership[cluster["cluster_id"]] = cluster["weight"]
    return membership


def _semantic_score(tags_a: list[str], tags_b: list[str], clusters: list[dict]) -> float:
    """
    Score semantic similarity between two tag lists via shared cluster membership.

    Formula: Jaccard-style over clusters.
      - numerator:   sum of weights for clusters that BOTH tag sets touch
      - denominator: sum of weights for clusters that EITHER tag set touches

    This gives a true 0-1 similarity: two items sharing all their relevant
    clusters score 1.0 regardless of how many total clusters exist.
    """
    clusters_a = _tag_to_clusters(tags_a, clusters)
    clusters_b = _tag_to_clusters(tags_b, clusters)

    shared_clusters = set(clusters_a) & set(clusters_b)
    union_clusters  = set(clusters_a) | set(clusters_b)

    if not union_clusters:
        return 0.0

    # Use clusters_a weight as canonical (same weight per cluster ID)
    weight_map = {c["cluster_id"]: c["weight"] for c in clusters}
    shared_weight = sum(weight_map[c] for c in shared_clusters)
    union_weight  = sum(weight_map[c] for c in union_clusters)

    return round(shared_weight / union_weight, 4)


def find_correlated(
    trigger_incident: dict,
    exclude_id: str,
) -> dict:
    """
    Find all incidents and tickets that are semantically correlated with
    the trigger incident.

    Returns:
      - correlated_incidents: list of {incident, score} dicts, sorted desc
      - correlated_tickets:   list of {ticket, score} dicts, sorted desc
      - context_dna:          the union of matched tags (fingerprint for the report)
      - top_clusters:         which semantic clusters drove the correlation
    """
    incidents = _load("incidents.json")["incidents"]
    tickets = _load("tickets.json")["tickets"]
    context = _load("context_layer.json")
    clusters = context["context_clusters"]
    threshold = context["correlation_confidence_threshold"]

    trigger_tags = trigger_incident.get("tags", [])

    # --- score other incidents ---
    correlated_incidents = []
    for inc in incidents:
        if inc["id"] == exclude_id:
            continue
        score = _semantic_score(trigger_tags, inc.get("tags", []), clusters)
        if score >= threshold:
            correlated_incidents.append({"incident": inc, "score": score})

    correlated_incidents.sort(key=lambda x: x["score"], reverse=True)

    # --- score tickets not already linked to this incident ---
    correlated_tickets = []
    for tkt in tickets:
        if tkt.get("linked_incident") == exclude_id:
            continue  # already captured in meaning layer
        score = _semantic_score(trigger_tags, tkt.get("tags", []), clusters)
        if score >= threshold:
            correlated_tickets.append({"ticket": tkt, "score": score})

    correlated_tickets.sort(key=lambda x: x["score"], reverse=True)

    # --- build context DNA (union of matched tags) ---
    matched_tags: set[str] = set(trigger_tags)
    for entry in correlated_incidents:
        matched_tags |= set(entry["incident"].get("tags", []))
    for entry in correlated_tickets:
        matched_tags |= set(entry["ticket"].get("tags", []))

    # --- identify top driving clusters ---
    trigger_membership = _tag_to_clusters(list(matched_tags), clusters)
    top_clusters = sorted(
        [
            {"cluster_id": cid, "name": next(c["name"] for c in clusters if c["cluster_id"] == cid)}
            for cid in trigger_membership
        ],
        key=lambda x: x["cluster_id"],
    )

    return {
        "correlated_incidents": correlated_incidents,
        "correlated_tickets": correlated_tickets,
        "context_dna": sorted(matched_tags),
        "top_clusters": top_clusters,
    }
