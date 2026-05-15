# Problem Management Agent

A working reference implementation of the Problem Management agent from Phase 01
of the ITSM Senior Track. It analyzes resolved incidents, detects recurring patterns
using semantic context-layer matching, and produces structured Problem Reports with
dual hypotheses, impact radius, and SME recommendations.

Built on top of the Change Management Context Layer base agent.

---

## What it does

When a major incident is resolved (or a volume of related tickets is detected), the
agent runs a five-step reasoning loop and either:

| Decision | Meaning |
|---|---|
| `PROBLEM_CREATED` | Recurring pattern detected → full Problem Report produced |
| `NO_PROBLEM` | Insufficient correlated evidence → unique event, no record created |
| `REFUSED` | Data quality too low (stale CMDB) → human must validate first |

---

## Architecture

| Layer | Module | Question answered |
|---|---|---|
| Meaning | `agent/meaning.py` | What is this incident? What services/metadata does it touch? |
| Correlation | `agent/correlation.py` | What other incidents/tickets are semantically related? |
| History | `agent/history.py` | Has this pattern occurred before? Who has resolved it? |
| Rules | `agent/rules.py` | Should a problem record be created? What policies apply? |
| Hypotheses | `agent/hypotheses.py` | What is likely causing this? What is the wildcard? |
| Report | `agent/report.py` | Assemble the final Problem Report |
| Harness | `agent/harness.py` | The five-step reasoning loop |

### Context Layer
Rather than keyword matching, the agent maps incident/ticket tags to **semantic
clusters** defined in `data/context_layer.json`. Correlation scoring uses a
Jaccard-over-clusters formula: two incidents that share all their relevant clusters
score 1.0, independent of how many total clusters exist. This is the "Context Layer
Management" approach from the spec.

---

## Quick start

```bash
pip install -r requirements.txt

python analyze.py INC-9904   # Recurring checkout latency → PROBLEM_CREATED
python analyze.py INC-9923   # Isolated wiki error       → NO_PROBLEM
python analyze.py INC-9801   # Stale CMDB / fraud-check  → REFUSED

pytest -v                    # All 24 tests
```

---

## The three scenarios

### INC-9904 — Recurring Checkout Latency (`PROBLEM_CREATED`)
- Checkout API 504 timeout, affecting 4,200 users, touching PCI-DSS regulated Payment Gateway
- Correlates with INC-9850 (flash-sale latency) and INC-9771 (SQL deadlock)
- Matches historical precedent PRB-2025-1102 (Nov 2025 checkout latency)
- Produces full Problem Report with primary/secondary hypotheses, SME suggestion (alice.chen), and PCI-DSS regulatory flag

### INC-9923 — Isolated Wiki 500 Error (`NO_PROBLEM`)
- Low-severity, low-user-count wiki session error
- No semantic overlap with any other incident or ticket
- Agent correctly refuses to create a Problem Record → prevents a false positive

### INC-9801 — Stale CMDB / Fraud-check Rollback (`REFUSED`)
- Critical incident on fraud-check service
- CMDB record for fraud-check is 90 days old (threshold: 30 days)
- Scaled confidence penalty drops data quality to 0.70, below the 0.75 action threshold
- Agent refuses to act on unreliable dependency data; a human must validate before any Problem Record is opened

---

## Problem Report structure

```
problem_id            PRB-YYYY-NNNN
generated_at          ISO timestamp
trigger_incident      Source incident ID
summary               title, semantic match %, classification, confidence
trigger               correlated incident IDs, ticket IDs, evidence count
context_dna           union of matched tags (semantic fingerprint)
top_semantic_clusters human-readable cluster names that drove correlation
timeline              chronological list of all correlated events
historical_precedent  best matching prior problem record
impact_radius         affected services + estimated total users impacted
hypotheses
  primary             statistically most likely root cause
  secondary           wildcard / low-probability alternative
suggested_sme         resolver with most related resolutions + rationale
regulatory_flag       PCI-DSS / DORA warning if applicable
cmdb_warnings         any stale or missing CMDB data
agent_limitations     accountability disclaimer (always present)
```

---

## Success criteria (from Phase 01 spec)

| Criterion | How it's validated |
|---|---|
| 90%+ duplicate detection accuracy | `test_correlated_incidents_found`: INC-9904 must correlate ≥2 prior incidents |
| Problem created in <15 min (vs 24h human) | Agent runs in milliseconds; no human review cycle required for correlation |
| 30% reduction in cancelled problem records | `test_classification_is_no_problem`: INC-9923 must not produce a record |

---

## Failure modes handled (from Phase 01 spec)

| Failure Mode | Mitigation |
|---|---|
| Correlation Error (false positive) | Jaccard-over-clusters scoring + recurrence threshold gates; NO_PROBLEM path |
| Context Blind (missed pattern) | Historical precedent fallback can trigger even with 0 correlated incidents |
| Political/Regulatory Accountability | REFUSED path + mandatory `agent_limitations` disclaimer + regulatory flag |

---

## Where production would differ

- Replace JSON files with real systems: vector DB (Pinecone/Weaviate) for semantic
  search, Neo4j for the service dependency graph, Open Policy Agent for rules,
  ServiceNow/Jira for ticket/incident data.
- Replace cluster-based scoring with proper embedding similarity (e.g. sentence-transformers).
- Wire CMDB freshness thresholds to real data-pipeline SLAs.
- Add kill-switch, audit log, and human-review queue for REFUSED decisions.
- Integrate with on-call tooling (PagerDuty) to route SME suggestion to an actual alert.

See the Phase 01 Problem Discovery document for full design rationale.
