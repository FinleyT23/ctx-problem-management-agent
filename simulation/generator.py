"""
simulation/generator.py — Random Incident Generator

Produces realistic randomized incidents by sampling from service profiles
and tag clusters. Each generated incident gets injected into the live
incident store so the agent can correlate against it in real time.
"""

import json
import random
import uuid
from datetime import datetime, timezone, timedelta
from pathlib import Path

DATA_DIR = Path(__file__).parent.parent / "data"

# ---------------------------------------------------------------------------
# Incident templates — each profile maps to one or more semantic clusters
# ---------------------------------------------------------------------------

INCIDENT_PROFILES = [
    {
        "name": "Checkout API Timeout",
        "severity_weights": {"critical": 0.4, "high": 0.4, "medium": 0.2},
        "affected_services": ["checkout-api", "payment-gateway", "orders-db"],
        "tag_pool": ["504", "gateway-timeout", "checkout", "latency", "timeout", "hang", "purchase", "mobile", "high-concurrency"],
        "title_variants": [
            "Checkout API returning 504 Gateway Timeout",
            "Users unable to complete purchase — checkout hanging",
            "Mobile checkout timing out during payment step",
            "Checkout latency spike — page not responding",
            "504 error on checkout API endpoint",
        ],
        "resolution_pool": ["alice.chen", "alice.chen", "alice.chen", "bob.martinez"],
        "resolution_notes": [
            "Restarted checkout-api pods. SQL deadlock on Orders table suspected.",
            "Increased DB connection pool as temporary mitigation.",
            "Rolled back recent deploy. Monitoring for recurrence.",
            "Identified missing index on Orders table. Applied fix.",
        ],
        "user_range": (800, 5000),
    },
    {
        "name": "SQL Deadlock / DB Integrity",
        "severity_weights": {"critical": 0.2, "high": 0.5, "medium": 0.3},
        "affected_services": ["orders-db", "checkout-api"],
        "tag_pool": ["sql-deadlock", "orders-db", "append-failure", "database", "sql", "records", "index", "locking", "deadlock"],
        "title_variants": [
            "Orders failing to append new records — deadlock detected",
            "Database table lock causing order failures",
            "SQL deadlock on Orders table under load",
            "Order records not saving — DB integrity error",
            "Table locking issue — orders-db unresponsive",
        ],
        "resolution_pool": ["bob.martinez", "bob.martinez", "alice.chen"],
        "resolution_notes": [
            "Added missing index on Orders.created_at. Deadlock cleared.",
            "Identified long-running transaction blocking writes. Terminated.",
            "DB connection pool exhausted. Increased pool size.",
        ],
        "user_range": (200, 2000),
    },
    {
        "name": "Payment Gateway Failure",
        "severity_weights": {"critical": 0.5, "high": 0.4, "medium": 0.1},
        "affected_services": ["payment-gateway", "checkout-api"],
        "tag_pool": ["payment", "payment-gateway", "transaction", "declined", "authorization", "purchase", "timeout"],
        "title_variants": [
            "Payment gateway returning errors — transactions failing",
            "Card authorization failing at checkout",
            "Payment processing down — all transactions declined",
            "Payment gateway timeout during high traffic",
        ],
        "resolution_pool": ["alice.chen", "diana.park", "diana.park"],
        "resolution_notes": [
            "Payment gateway provider confirmed upstream issue. Resolved externally.",
            "Rate limiting on gateway API hit. Throttling adjusted.",
            "SSL certificate on payment-gateway expired. Rotated.",
        ],
        "user_range": (500, 6000),
    },
    {
        "name": "Fraud Check Unresponsive",
        "severity_weights": {"critical": 0.6, "high": 0.3, "medium": 0.1},
        "affected_services": ["fraud-check", "checkout-api"],
        "tag_pool": ["fraud-check", "unresponsive", "deploy", "rollback", "checkout", "dependency"],
        "title_variants": [
            "Fraud-check service unresponsive after deploy",
            "Fraud detection offline — blocking checkout",
            "fraud-check pod crashing on startup",
            "Fraud check returning 503 — checkout impacted",
        ],
        "resolution_pool": ["alice.chen", "carlos.diaz"],
        "resolution_notes": [
            "Rolled back bad deploy. Root cause under investigation.",
            "Restarted fraud-check pods. Memory leak suspected.",
        ],
        "user_range": (1000, 4000),
    },
    {
        "name": "Internal Tool Glitch",
        "severity_weights": {"critical": 0.0, "high": 0.1, "medium": 0.4, "low": 0.5},
        "affected_services": ["internal-wiki"],
        "tag_pool": ["wiki", "500", "session", "cache", "broken", "internal"],
        "title_variants": [
            "Internal wiki returning 500 error",
            "Wiki pages not loading this morning",
            "Session timeout on internal dashboard",
            "Internal tool cache stale — pages broken",
        ],
        "resolution_pool": ["carlos.diaz", "carlos.diaz", "diana.park"],
        "resolution_notes": [
            "Cleared cache. Session token had expired.",
            "Restarted wiki service. Back online.",
        ],
        "user_range": (5, 50),
    },
]


def _pick_severity(weights: dict) -> str:
    severities = list(weights.keys())
    probs = list(weights.values())
    return random.choices(severities, weights=probs, k=1)[0]


def _make_incident_id() -> str:
    """Generate a unique incident ID in INC-XXXX format."""
    return f"INC-SIM-{random.randint(1000, 9999)}"


def generate_incident(profile: dict | None = None, bias_profile: str | None = None) -> dict:
    """
    Generate a single random incident.

    Args:
        profile:      explicit profile dict to use (skips random selection)
        bias_profile: name of a profile to weight toward (2x probability)

    Returns a dict compatible with the incidents.json schema.
    """
    if profile is None:
        weights = []
        for p in INCIDENT_PROFILES:
            w = 2 if (bias_profile and p["name"] == bias_profile) else 1
            weights.append(w)
        profile = random.choices(INCIDENT_PROFILES, weights=weights, k=1)[0]

    now = datetime.now(timezone.utc)
    resolved_at = now + timedelta(minutes=random.randint(15, 180))

    # Sample 3-6 tags from the pool
    n_tags = random.randint(3, min(6, len(profile["tag_pool"])))
    tags = random.sample(profile["tag_pool"], n_tags)

    severity = _pick_severity(profile["severity_weights"])
    users = random.randint(*profile["user_range"])
    resolver = random.choice(profile["resolution_pool"])
    title = random.choice(profile["title_variants"])
    notes = random.choice(profile["resolution_notes"])

    return {
        "id": _make_incident_id(),
        "title": title,
        "status": "resolved",
        "severity": severity,
        "created_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "resolved_at": resolved_at.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "affected_services": profile["affected_services"],
        "affected_users": users,
        "resolved_by": resolver,
        "resolution_notes": notes,
        "tags": tags,
        "_profile": profile["name"],  # metadata for display only
    }


def inject_incident(incident: dict) -> None:
    """
    Inject a generated incident into the live incidents.json store
    so the correlation engine can see it immediately.
    """
    path = DATA_DIR / "incidents.json"
    with open(path) as f:
        data = json.load(f)
    data["incidents"].append(incident)
    with open(path, "w") as f:
        json.dump(data, f, indent=2)


def reset_incidents() -> None:
    """
    Remove all SIM-prefixed incidents from the store (clean up after simulation).
    """
    path = DATA_DIR / "incidents.json"
    with open(path) as f:
        data = json.load(f)
    data["incidents"] = [i for i in data["incidents"] if not i["id"].startswith("INC-SIM-")]
    with open(path, "w") as f:
        json.dump(data, f, indent=2)
