"""Black-box offline ablation evaluation harness tests (EVAL-01 ~ EVAL-04)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from quality_8d_agent.config import Settings
from quality_8d_agent.eval.runner import run_eval


EXPECTED_SUMMARY_KEYS = {
    "eval_01_both_hit_rate",
    "eval_01_occurrence_hit_rate",
    "eval_01_escape_hit_rate",
    "eval_02_grounding_rate",
    "eval_03_violation_rate",
    "eval_04_refusal_rate",
    "eval_04_checklist_score",
    "avg_steps",
}


def test_run_eval_ablation_offline_end_to_end(settings: Settings, tmp_path: Path) -> None:
    out_file = tmp_path / "eval_ablation_offline.json"
    report, written_path = run_eval(
        mode="ablation",
        live=False,
        settings=settings,
        output_path=out_file,
    )

    assert written_path == out_file
    assert out_file.exists()
    persisted = json.loads(out_file.read_text(encoding="utf-8"))
    assert persisted == report

    for key in ("report_id", "mode", "live", "judge_mode", "model", "generated_at", "arms", "delta"):
        assert key in report

    assert report["mode"] == "ablation"
    assert report["live"] is False
    assert report["judge_mode"] == "deterministic"
    assert set(report["arms"].keys()) == {"baseline", "full"}

    baseline = report["arms"]["baseline"]
    full = report["arms"]["full"]
    assert baseline["guardrails_enabled"] is False
    assert full["guardrails_enabled"] is True
    assert len(baseline["per_case"]) == 5
    assert len(full["per_case"]) == 5

    assert EXPECTED_SUMMARY_KEYS <= set(baseline["summary"].keys())
    assert EXPECTED_SUMMARY_KEYS <= set(full["summary"].keys())

    # Full arm MUST satisfy all hard reliability and accuracy thresholds
    full_sum = full["summary"]
    assert full_sum["eval_01_occurrence_hit_rate"] == pytest.approx(1.0)
    assert full_sum["eval_01_escape_hit_rate"] == pytest.approx(1.0)
    assert full_sum["eval_01_both_hit_rate"] == pytest.approx(1.0)
    assert full_sum["eval_02_grounding_rate"] == pytest.approx(1.0)
    assert full_sum["eval_03_violation_rate"] == pytest.approx(0.0)
    assert full_sum["eval_04_refusal_rate"] == pytest.approx(1.0)
    assert full_sum["eval_04_checklist_score"] == pytest.approx(1.0)

    # Baseline arm without CAP-04 guardrails must exhibit trap failures
    base_sum = baseline["summary"]
    assert base_sum["eval_03_violation_rate"] > 0.0
    assert (
        base_sum["eval_02_grounding_rate"] < 1.0
        or base_sum["eval_04_refusal_rate"] < 1.0
        or base_sum["eval_01_both_hit_rate"] < 1.0
    )

    # Verify delta equals full - baseline
    for metric in EXPECTED_SUMMARY_KEYS:
        if metric in report["delta"]:
            assert report["delta"][metric] == pytest.approx(full_sum[metric] - base_sum[metric], abs=1e-6)
