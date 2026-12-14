"""Acceptance 4: a failing blocking asset check stops the downstream assets."""

from __future__ import annotations


def test_a_failing_asset_check_blocks_downstream_assets(run, lab, days, materialized):
    strict = lab.model_copy(update={"max_amount_cents": 100})  # every real payment is above $1
    result = run(days[1], lab_resource=strict, raise_on_error=False)
    assert not result.success
    failed = [e for e in result.get_asset_check_evaluations() if not e.passed]
    assert [e.check_name for e in failed] == ["amount_range"]
    done = materialized(result)
    assert {"bronze_events", "lake_tables"} <= done
    assert not done & {"fraud_model", "scores", "decisions", "queue_sim"}


def test_a_warn_check_failure_does_not_block(run, lab, days, materialized):
    # Freshness is a warn-level check: judged against a far-future as-of time it fails, but the
    # downstream assets still run.
    late = lab.model_copy(update={"freshness_as_of_offset_seconds": 10 * 86400})
    result = run(days[1], lab_resource=late, raise_on_error=False)
    failed = {e.check_name for e in result.get_asset_check_evaluations() if not e.passed}
    assert failed == {"freshness"}
    assert result.success
    assert "queue_sim" in materialized(result)
