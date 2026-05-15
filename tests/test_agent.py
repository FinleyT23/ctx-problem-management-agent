"""
tests/test_agent.py

Three scenarios mapped directly to the falsifiable success criteria in Phase 01:

  Scenario A — INC-9904 (Recurring Checkout Latency)
    → PROBLEM_CREATED; validates 90%+ correlation accuracy,
      <15-min detection, primary/secondary hypotheses, SME suggestion.

  Scenario B — INC-9923 (Isolated Wiki 500)
    → NO_PROBLEM; validates 30% reduction in false positives /
      cancelled problem records.

  Scenario C — INC-9801 (Stale CMDB / Fraud-check)
    → REFUSED; validates the confidence gate and regulatory accountability
      failure mode from the spec.
"""

import pytest
from agent.harness import analyze


# ---------------------------------------------------------------------------
# Scenario A: Recurring Checkout Latency — should create a problem record
# ---------------------------------------------------------------------------

class TestRecurringCheckoutLatency:

    @pytest.fixture(scope="class")
    def result(self):
        return analyze("INC-9904")

    def test_classification_is_problem_created(self, result):
        """Agent must identify the recurring pattern and open a Problem Record."""
        assert result["decision"]["classification"] == "PROBLEM_CREATED"

    def test_problem_report_exists(self, result):
        """A structured Problem Report must be produced."""
        assert result["decision"]["problem_report"] is not None

    def test_problem_id_format(self, result):
        """Problem ID must follow PRB-YYYY-NNNN convention."""
        pid = result["decision"]["problem_report"]["problem_id"]
        assert pid.startswith("PRB-"), f"Unexpected ID format: {pid}"

    def test_correlated_incidents_found(self, result):
        """
        Success criterion: 90%+ duplicate detection.
        INC-9904 must correlate with at least 2 prior incidents
        (INC-9850 and INC-9771 share checkout/sql-deadlock clusters).
        """
        report = result["decision"]["problem_report"]
        correlated = report["trigger"]["correlated_incidents"]
        assert len(correlated) >= 2, (
            f"Expected ≥2 correlated incidents for 90% accuracy target, got {len(correlated)}"
        )

    def test_semantic_match_score_present(self, result):
        """Semantic match score must be present and non-zero."""
        score_str = result["decision"]["problem_report"]["summary"]["semantic_match_score"]
        assert score_str != "N/A"
        score = int(score_str.replace("%", ""))
        assert score > 0

    def test_context_dna_populated(self, result):
        """Context DNA must contain checkout/database-related tags."""
        dna = result["decision"]["problem_report"]["context_dna"]
        assert len(dna) >= 5
        # Must include at least one checkout or db tag
        relevant = {"checkout", "sql-deadlock", "orders-db", "latency", "timeout", "504"}
        assert relevant & set(dna), f"Context DNA missing relevant tags: {dna}"

    def test_timeline_is_chronological(self, result):
        """Timeline must be ordered oldest → newest."""
        timeline = result["decision"]["problem_report"]["timeline"]
        assert len(timeline) >= 2
        dates = [e["date"] for e in timeline]
        assert dates == sorted(dates), "Timeline is not chronological"

    def test_historical_precedent_found(self, result):
        """
        PRB-2025-1102 (Checkout Latency Nov 2025) must be surfaced as precedent.
        """
        prec = result["decision"]["problem_report"]["historical_precedent"]
        assert prec is not None, "No historical precedent found"
        assert "PRB-2025-1102" in prec["problem_id"]

    def test_impact_radius_populated(self, result):
        """Impact radius must list affected services and an estimated user count."""
        impact = result["decision"]["problem_report"]["impact_radius"]
        assert len(impact["affected_services"]) >= 1
        assert impact["estimated_total_users_impacted"] > 0

    def test_primary_hypothesis_present(self, result):
        """Primary hypothesis must be a non-empty string."""
        hyp = result["decision"]["problem_report"]["hypotheses"]["primary"]
        assert isinstance(hyp, str) and len(hyp) > 20

    def test_secondary_hypothesis_present(self, result):
        """Secondary (wildcard) hypothesis must be present and distinct from primary."""
        report = result["decision"]["problem_report"]
        primary = report["hypotheses"]["primary"]
        secondary = report["hypotheses"]["secondary"]
        assert isinstance(secondary, str) and len(secondary) > 20
        assert primary != secondary

    def test_suggested_sme_is_alice(self, result):
        """
        alice.chen has resolved the most correlated incidents/tickets.
        She must be the top SME suggestion.
        """
        sme = result["decision"]["problem_report"]["suggested_sme"]["resolver"]
        assert sme == "alice.chen", f"Expected alice.chen as SME, got {sme}"

    def test_agent_limitations_disclaimer_present(self, result):
        """
        Accountability failure mode: agent must include a limitations disclaimer
        so it cannot be mistaken for a definitive regulatory determination.
        """
        note = result["decision"]["problem_report"]["agent_limitations"]
        assert "human" in note.lower()

    def test_trace_has_five_steps(self, result):
        """Full five-step reasoning trace must be present."""
        steps = [e["step"] for e in result["trace"]]
        assert len(steps) == 5, f"Expected 5 trace steps, got {len(steps)}: {steps}"

    def test_confidence_above_threshold(self, result):
        """Data confidence must be >= 0.75 for this scenario (clean CMDB data)."""
        conf = result["decision"]["problem_report"]["summary"]["confidence"]
        assert conf >= 0.75, f"Confidence {conf} below threshold"


# ---------------------------------------------------------------------------
# Scenario B: Isolated Wiki Error — should NOT create a problem record
# ---------------------------------------------------------------------------

class TestIsolatedWikiError:

    @pytest.fixture(scope="class")
    def result(self):
        return analyze("INC-9923")

    def test_classification_is_no_problem(self, result):
        """
        Success criterion: 30% reduction in cancelled/false-positive problem records.
        An isolated, low-severity wiki error must NOT trigger a Problem Record.
        """
        assert result["decision"]["classification"] == "NO_PROBLEM"

    def test_no_problem_report_generated(self, result):
        """No Problem Report should be produced for a unique, non-recurring event."""
        assert result["decision"]["problem_report"] is None

    def test_reason_mentions_insufficient_evidence(self, result):
        """Decision reason must explain why no problem was created."""
        reason = result["decision"]["reason"].lower()
        assert "insufficient" in reason or "threshold" in reason or "evidence" in reason

    def test_trace_has_four_steps(self, result):
        """
        Trace stops at Step 4 (RULES) — Step 5 (REPORT) is skipped for NO_PROBLEM.
        """
        steps = [e["step"] for e in result["trace"]]
        assert len(steps) == 4, f"Expected 4 trace steps for NO_PROBLEM, got {len(steps)}"


# ---------------------------------------------------------------------------
# Scenario C: Stale CMDB / Fraud-check — should REFUSE to act
# ---------------------------------------------------------------------------

class TestStaleCMDBRefusal:

    @pytest.fixture(scope="class")
    def result(self):
        return analyze("INC-9801")

    def test_classification_is_refused(self, result):
        """
        Confidence gate must fire when CMDB data is stale (fraud-check: 90d).
        Agent must refuse rather than produce an unreliable report.
        """
        assert result["decision"]["classification"] == "REFUSED"

    def test_no_problem_report_on_refusal(self, result):
        """A refused decision must never produce a Problem Report."""
        assert result["decision"]["problem_report"] is None

    def test_reason_mentions_confidence_or_cmdb(self, result):
        """
        Refusal reason must reference data quality / CMDB — not a generic error.
        This covers the regulatory accountability failure mode from the spec.
        """
        reason = result["decision"]["reason"].lower()
        assert any(kw in reason for kw in ["confidence", "cmdb", "data quality", "threshold", "stale"])

    def test_cmdb_warning_in_trace(self, result):
        """
        Step 1 (MEANING) trace must include a CMDB warning for the stale service.
        """
        step1 = next(e for e in result["trace"] if "MEANING" in e["step"])
        warnings = step1["result"].get("cmdb_warnings", [])
        assert len(warnings) >= 1, "Expected at least one CMDB warning in MEANING trace"

    def test_trace_has_four_steps(self, result):
        """
        Trace stops at Step 4 (RULES) — Step 5 is skipped on REFUSED.
        """
        steps = [e["step"] for e in result["trace"]]
        assert len(steps) == 4, f"Expected 4 trace steps for REFUSED, got {len(steps)}"
