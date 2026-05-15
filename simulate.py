"""
simulate.py — Real-time Problem Management Agent Simulation

Generates random resolved incidents one at a time, feeds each into the
agent, and watches for a Problem Report to fire automatically.

Usage:
    python simulate.py                  # real-time mode (3s between incidents)
    python simulate.py --fast           # instant mode (no delays)
    python simulate.py --bias checkout  # weight toward checkout incidents
    python simulate.py --max 20         # stop after 20 incidents max
"""

import argparse
import sys
import time
import os
from datetime import datetime, timezone

# ── color codes (auto-disabled if not a tty) ──────────────────────────────
USE_COLOR = sys.stdout.isatty() or os.environ.get("FORCE_COLOR")

def _c(code: str, text: str) -> str:
    if not USE_COLOR:
        return text
    return f"\033[{code}m{text}\033[0m"

RED    = lambda t: _c("91", t)
YELLOW = lambda t: _c("93", t)
GREEN  = lambda t: _c("92", t)
CYAN   = lambda t: _c("96", t)
BOLD   = lambda t: _c("1",  t)
DIM    = lambda t: _c("2",  t)
BLUE   = lambda t: _c("94", t)
MAGENTA= lambda t: _c("95", t)

# ── imports ───────────────────────────────────────────────────────────────
from simulation.generator import (
    generate_incident,
    inject_incident,
    reset_incidents,
    INCIDENT_PROFILES,
)
from agent.harness import analyze

# ── severity colors ───────────────────────────────────────────────────────
SEV_COLOR = {
    "critical": RED,
    "high":     YELLOW,
    "medium":   CYAN,
    "low":      DIM,
}


def _sev(s: str) -> str:
    fn = SEV_COLOR.get(s, lambda x: x)
    return fn(s.upper())


def _hr(char: str = "─", width: int = 70) -> str:
    return DIM(char * width)


def _ts() -> str:
    return DIM(datetime.now(timezone.utc).strftime("%H:%M:%S"))


def _print_incident_arrival(incident: dict, n: int) -> None:
    print()
    print(_hr())
    print(f"  {BOLD(f'[INCIDENT #{n}]')}  {_ts()}")
    print(f"  {BOLD('ID')}       : {CYAN(incident['id'])}")
    print(f"  {BOLD('Title')}    : {incident['title']}")
    print(f"  {BOLD('Severity')} : {_sev(incident['severity'])}")
    print(f"  {BOLD('Services')} : {', '.join(incident['affected_services'])}")
    print(f"  {BOLD('Users')}    : ~{incident['affected_users']:,}")
    print(f"  {BOLD('Resolver')} : {incident['resolved_by']}")
    print(f"  {BOLD('Tags')}     : {', '.join(incident['tags'])}")
    print(f"  {DIM('Profile')}  : {incident['_profile']}")


def _print_agent_check(result: dict, incident_id: str) -> None:
    classification = result["decision"]["classification"]
    reason = result["decision"]["reason"]

    if classification == "PROBLEM_CREATED":
        print(f"  {BOLD('Agent')}    : {GREEN('▶ PROBLEM THRESHOLD CROSSED')} — generating report...")
    elif classification == "NO_PROBLEM":
        print(f"  {BOLD('Agent')}    : {DIM('○ No pattern yet')} — {DIM(reason[:60])}")
    elif classification == "REFUSED":
        print(f"  {BOLD('Agent')}    : {YELLOW('⚠ REFUSED')} — {reason[:60]}")

    # Show correlation count from trace step 2
    step2 = next((e for e in result["trace"] if "CORRELATION" in e["step"]), None)
    if step2:
        n_inc = len(step2["result"].get("correlated_incidents", []))
        n_tkt = len(step2["result"].get("correlated_tickets", []))
        conf  = result["trace"][0]["result"].get("data_confidence", 1.0)
        print(f"  {DIM('Correlated')}: {n_inc} incident(s), {n_tkt} ticket(s)  |  confidence: {conf:.0%}")


def _print_problem_report(report: dict) -> None:
    print()
    print()
    print("═" * 70)
    print(f"  {BOLD(GREEN('🚨  PROBLEM REPORT GENERATED'))}  {_ts()}")
    print("═" * 70)
    print()
    print(f"  {BOLD('Problem ID')}    : {CYAN(report['problem_id'])}")
    print(f"  {BOLD('Classification')}: {MAGENTA(report['summary']['classification'])}")
    print(f"  {BOLD('Confidence')}    : {report['summary']['confidence']:.0%}")
    print(f"  {BOLD('Semantic Match')}: {report['summary']['semantic_match_score']}")
    print()
    print(f"  {BOLD('TRIGGER')}")
    print(f"    Incident     : {report['trigger']['incident']}")
    print(f"    Evidence     : {report['trigger']['evidence_count']} correlated items")
    corr = report['trigger']['correlated_incidents']
    if corr:
        print(f"    Correlated   : {', '.join(c['id'] for c in corr)}")
    tkts = report['trigger']['correlated_tickets']
    if tkts:
        print(f"    Tickets      : {', '.join(tkts[:5])}{'...' if len(tkts) > 5 else ''}")
    print()
    print(f"  {BOLD('CONTEXT DNA')}")
    dna = report['context_dna']
    print(f"    {', '.join(dna[:10])}{'...' if len(dna) > 10 else ''}")
    print(f"    Clusters: {', '.join(report['top_semantic_clusters'])}")
    print()
    print(f"  {BOLD('TIMELINE')}")
    for event in report["timeline"]:
        sev_fn = SEV_COLOR.get(event["severity"], lambda x: x)
        sev_label = sev_fn(event['severity'].upper().ljust(8))
        print(f"    {DIM(event['date'][:10])}  [{sev_label}]  {event['id']} — {event['title'][:45]}")
    print()
    prec = report.get("historical_precedent")
    if prec:
        print(f"  {BOLD('PRECEDENT')}     : {prec['problem_id']} (score {prec['score']:.0%})")
        print(f"    {DIM(prec['title'])}")
        print(f"    {YELLOW('⚠')} {prec['note']}")
        print()
    impact = report["impact_radius"]
    print(f"  {BOLD('IMPACT RADIUS')}")
    print(f"    Services : {', '.join(impact['affected_services'])}")
    print(f"    Users    : ~{impact['estimated_total_users_impacted']:,} estimated")
    print()
    print(f"  {BOLD('PRIMARY HYPOTHESIS')}")
    # Word-wrap at 60 chars
    hyp = report["hypotheses"]["primary"]
    words = hyp.split()
    line, lines = [], []
    for w in words:
        if sum(len(x)+1 for x in line) + len(w) > 60:
            lines.append(" ".join(line))
            line = [w]
        else:
            line.append(w)
    if line:
        lines.append(" ".join(line))
    for l in lines:
        print(f"    {l}")
    print()
    print(f"  {BOLD('SECONDARY HYPOTHESIS')} {DIM('(wildcard)')}")
    hyp2 = report["hypotheses"]["secondary"]
    words2 = hyp2.split()
    line, lines = [], []
    for w in words2:
        if sum(len(x)+1 for x in line) + len(w) > 60:
            lines.append(" ".join(line))
            line = [w]
        else:
            line.append(w)
    if line:
        lines.append(" ".join(line))
    for l in lines:
        print(f"    {l}")
    print()
    sme = report["suggested_sme"]
    print(f"  {BOLD('SUGGESTED SME')}  : {GREEN(sme['resolver'])} ({sme['resolution_count']} related resolutions)")
    print()
    if report.get("regulatory_flag"):
        print(f"  {YELLOW('⚠ REGULATORY')}  : {report['regulatory_flag']}")
        print()
    if report.get("cmdb_warnings"):
        for w in report["cmdb_warnings"]:
            print(f"  {YELLOW('⚠ CMDB')}       : {w}")
        print()
    print(f"  {DIM('Agent Note')}    : {report['agent_limitations']}")
    print()
    print("═" * 70)
    print()


def _spinner(delay: float) -> None:
    """Show a countdown animation between incidents."""
    if not USE_COLOR or delay < 0.5:
        time.sleep(delay)
        return
    frames = ["⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏"]
    end = time.time() + delay
    i = 0
    while time.time() < end:
        remaining = max(0, end - time.time())
        print(f"\r  {DIM(frames[i % len(frames)])} Next incident arriving in {remaining:.1f}s...", end="", flush=True)
        time.sleep(0.1)
        i += 1
    print("\r" + " " * 55 + "\r", end="", flush=True)


def run_simulation(
    delay: float = 3.0,
    bias_profile: str | None = None,
    max_incidents: int = 30,
) -> None:
    # Clean up any previous sim incidents
    reset_incidents()

    print()
    print("═" * 70)
    print(f"  {BOLD('PROBLEM MANAGEMENT AGENT — LIVE SIMULATION')}")
    print("═" * 70)
    mode_str = 'Real-time (2–5s random intervals)' if delay > 0 else 'Fast (no delay)'
    print(f"  Mode     : {mode_str}")
    print(f"  Bias     : {bias_profile or 'Random (all profiles)'}")
    print(f"  Max      : {max_incidents} incidents")
    print(f"  Press    : Ctrl+C to stop early")
    print("═" * 70)

    incident_count = 0
    problem_fired = False

    try:
        while incident_count < max_incidents and not problem_fired:
            # Generate and inject a new incident
            incident = generate_incident(bias_profile=bias_profile)
            inject_incident(incident)
            incident_count += 1

            _print_incident_arrival(incident, incident_count)

            # Only run the agent on non-trivial severities
            if incident["severity"] in ("critical", "high"):
                print(f"  {DIM('Agent')}    : checking for patterns...")
                result = analyze(incident["id"])
                _print_agent_check(result, incident["id"])

                if result["decision"]["classification"] == "PROBLEM_CREATED":
                    problem_fired = True
                    _print_problem_report(result["decision"]["problem_report"])
            else:
                print(DIM(f"  Agent    : severity={incident['severity']} — below monitoring threshold, skipping"))

            if not problem_fired:
                _spinner(random.uniform(2.0, 5.0) if delay > 0 else 0.0)

    except KeyboardInterrupt:
        print(f"\n\n  {YELLOW('Simulation interrupted by user.')}")

    finally:
        reset_incidents()
        if not problem_fired:
            print()
            print(_hr())
            print(f"  {DIM('Simulation ended.')} {incident_count} incident(s) generated. No problem threshold crossed.")
            print(_hr())
        print()


def main() -> None:
    parser = argparse.ArgumentParser(description="Problem Management Agent Simulation")
    parser.add_argument("--fast",  action="store_true", help="No delay between incidents")
    parser.add_argument("--bias",  type=str, default=None,
                        help="Profile name to bias toward: 'checkout', 'sql', 'payment', 'fraud', 'wiki'")
    parser.add_argument("--max",   type=int, default=30, help="Max incidents before stopping")
    parser.add_argument("--delay", type=float, default=3.0, help="Seconds between incidents (default 3)")
    args = parser.parse_args()

    # Resolve bias shorthand
    bias_map = {
        "checkout": "Checkout API Timeout",
        "sql":      "SQL Deadlock / DB Integrity",
        "payment":  "Payment Gateway Failure",
        "fraud":    "Fraud Check Unresponsive",
        "wiki":     "Internal Tool Glitch",
    }
    bias = bias_map.get(args.bias, args.bias)

    delay = 0.0 if args.fast else args.delay
    run_simulation(delay=delay, bias_profile=bias, max_incidents=args.max)


if __name__ == "__main__":
    main()
