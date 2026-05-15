"""
agent/hypotheses.py — Hypothesis Engine

Answers: "What is likely causing this, and what is the wildcard possibility?"

Generates two hypotheses from the correlated evidence:
  - Primary:   the statistically most likely root cause given pattern matches
  - Secondary: a lower-probability wildcard based on weaker signal clusters

Does NOT make definitive claims — produces structured hypotheses for human
investigators to validate. This preserves accountability (the spec's
political/regulatory failure mode).
"""

from __future__ import annotations


# Hypothesis templates keyed to context cluster IDs.
# Each template takes evidence placeholders via .format(**kwargs).

_PRIMARY_TEMPLATES: dict[str, str] = {
    "CC-001": (
        "Database locking or connection pool exhaustion during high-concurrency writes "
        "is causing checkout API latency. Evidence: {inc_titles}. "
        "Likely exacerbated by promotional traffic (e.g. sales events)."
    ),
    "CC-002": (
        "Missing or degraded database index on the Orders table is causing SQL deadlocks "
        "and record-append failures. Evidence: {inc_titles}."
    ),
    "CC-003": (
        "Payment gateway is failing under load due to upstream dependency (checkout-api or orders-db) "
        "instability. Evidence: {inc_titles}."
    ),
    "CC-004": (
        "A recent deployment introduced a regression affecting service stability. "
        "Evidence: {inc_titles}. Recommend reviewing recent release notes and rollback logs."
    ),
    "CC-005": (
        "Stale CMDB data is masking the true dependency chain, preventing accurate root-cause "
        "tracing. Evidence: {inc_titles}. CMDB audit required before further investigation."
    ),
}

_SECONDARY_TEMPLATES: dict[str, str] = {
    "CC-001": (
        "Wildcard: A previous patch (e.g. connection pool increase) may have reached capacity "
        "limits after organic traffic growth, masking the original fix as still effective."
    ),
    "CC-002": (
        "Wildcard: An ORM or application-layer change (not a DB schema change) may be "
        "generating non-optimal queries that bypass existing indexes."
    ),
    "CC-003": (
        "Wildcard: A third-party payment processor SLA degradation (not internal) may be "
        "contributing — check external status pages."
    ),
    "CC-004": (
        "Wildcard: A silent config change (feature flag, environment variable) rather than "
        "a code deploy may be the root cause."
    ),
    "CC-005": (
        "Wildcard: The CMDB staleness may itself be a symptom of a deeper infrastructure "
        "automation failure (e.g. broken CMDB sync pipeline)."
    ),
}

_DEFAULT_PRIMARY = (
    "Insufficient semantic signal to generate a specific hypothesis. "
    "Manual investigation required. Review the context DNA and timeline for patterns."
)
_DEFAULT_SECONDARY = (
    "Wildcard: An environmental change (network, cloud provider, third-party dependency) "
    "outside the visible incident scope may be contributing."
)


def generate_hypotheses(
    top_clusters: list[dict],
    correlated_incidents: list[dict],
) -> dict:
    """
    Generate primary and secondary hypotheses from top semantic clusters.

    Args:
        top_clusters:         list of {cluster_id, name} from correlation layer
        correlated_incidents: list of {incident, score} for evidence titles

    Returns:
        {primary: str, secondary: str, driving_cluster: str | None}
    """
    if not top_clusters:
        return {
            "primary": _DEFAULT_PRIMARY,
            "secondary": _DEFAULT_SECONDARY,
            "driving_cluster": None,
        }

    # Use cluster order from correlation (already weighted by semantic scoring)
    driving = top_clusters[0]["cluster_id"]
    secondary_cluster = top_clusters[1]["cluster_id"] if len(top_clusters) > 1 else None

    inc_titles = "; ".join(
        f"{e['incident']['id']} ({e['incident']['title']})"
        for e in correlated_incidents[:3]
    ) or "no prior correlated incidents"

    primary = _PRIMARY_TEMPLATES.get(driving, _DEFAULT_PRIMARY).format(
        inc_titles=inc_titles
    )
    secondary = _SECONDARY_TEMPLATES.get(
        secondary_cluster or driving, _DEFAULT_SECONDARY
    )

    return {
        "primary": primary,
        "secondary": secondary,
        "driving_cluster": driving,
    }
