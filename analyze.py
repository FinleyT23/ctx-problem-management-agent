"""
analyze.py — run the Problem Management agent against a resolved incident.

Usage:
    python analyze.py INC-9904   # Recurring checkout latency → PROBLEM_CREATED
    python analyze.py INC-9923   # Isolated wiki error → NO_PROBLEM
    python analyze.py INC-9801   # Stale CMDB data → REFUSED
"""

import json
import sys
from agent.harness import analyze


def _fmt(val) -> str:
    s = json.dumps(val, default=str, indent=2)
    if len(s) <= 200:
        return s.replace("\n", " ").replace("  ", " ")
    return s


def print_trace(result: dict) -> None:
    print()
    print("=" * 70)
    print("  AGENT TRACE")
    print("=" * 70)
    for entry in result["trace"]:
        print(f"\n[{entry['step']}] {entry['action']}")
        print(f"  → {_fmt(entry['result'])}")

    print()
    print("=" * 70)
    print("  DECISION")
    print("=" * 70)
    d = result["decision"]
    print(f"  Classification : {d['classification']}")
    print(f"  Reason         : {d['reason']}")

    report = d.get("problem_report")
    if report:
        print()
        print("=" * 70)
        print(f"  PROBLEM REPORT — {report['problem_id']}")
        print("=" * 70)
        print(f"  Summary        : {report['summary']['title']}")
        print(f"  Semantic Match : {report['summary']['semantic_match_score']}")
        print(f"  Classification : {report['summary']['classification']}")
        print(f"  Confidence     : {report['summary']['confidence']:.0%}")
        print()
        print(f"  Trigger        : {report['trigger']['incident']}")
        print(f"  Evidence Count : {report['trigger']['evidence_count']} correlated items")
        print(f"  Correlated IDs : {report['trigger']['correlated_incidents']}")
        print(f"  All Tickets    : {report['trigger']['correlated_tickets']}")
        print()
        print(f"  Context DNA    : {', '.join(report['context_dna'][:8])}{'...' if len(report['context_dna']) > 8 else ''}")
        print(f"  Clusters       : {', '.join(report['top_semantic_clusters'])}")
        print()
        print("  TIMELINE:")
        for event in report["timeline"]:
            print(f"    {event['date'][:10]}  [{event['severity'].upper():8}]  {event['id']} — {event['title']}")
        print()
        prec = report.get("historical_precedent")
        if prec:
            print(f"  Precedent      : {prec['problem_id']} (score {prec['score']:.0%})")
            print(f"                   {prec['title']}")
            print(f"                   ⚠ {prec['note']}")
        print()
        impact = report["impact_radius"]
        print(f"  Impact Radius  : {', '.join(impact['affected_services'])}")
        print(f"  Users Impacted : ~{impact['estimated_total_users_impacted']:,}")
        print()
        print(f"  PRIMARY HYPOTHESIS:")
        print(f"    {report['hypotheses']['primary']}")
        print()
        print(f"  SECONDARY HYPOTHESIS (wildcard):")
        print(f"    {report['hypotheses']['secondary']}")
        print()
        sme = report["suggested_sme"]
        print(f"  Suggested SME  : {sme['resolver']} ({sme['resolution_count']} related resolutions)")
        print(f"                   {sme['rationale']}")
        print()
        if report.get("regulatory_flag"):
            print(f"  ⚠ REGULATORY   : {report['regulatory_flag']}")
            print()
        if report.get("cmdb_warnings"):
            for w in report["cmdb_warnings"]:
                print(f"  ⚠ CMDB WARNING : {w}")
            print()
        print(f"  Agent Note     : {report['agent_limitations']}")

    print("=" * 70)
    print()


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        raise SystemExit(1)

    incident_id = sys.argv[1]
    print(f"\nAnalyzing {incident_id} for problem pattern...")
    result = analyze(incident_id)
    print_trace(result)


if __name__ == "__main__":
    main()
