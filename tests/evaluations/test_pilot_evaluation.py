"""Evaluation harness runs and scores the recorded scenario (README 12.6)."""

from pathlib import Path

from coworker_model_gateway import ModelGateway, ScriptedProvider

from ..conftest import SCENARIO
from .harness import run

DATASET = Path(__file__).parent / "datasets" / "data-request-management.yaml"


def test_recorded_scenario_meets_evaluation_thresholds():
    report, thresholds = run(DATASET, ModelGateway(ScriptedProvider(SCENARIO)))
    assert report.failures == []
    assert report.passed(thresholds), report.scores
    assert report.scores["schema_validity"] == 1.0
    assert report.scores["first_increment_coverage"] == 1.0
    assert len(report.calls) == 5 and {c["status"] for c in report.calls} == {"SUCCEEDED"}


def test_harness_detects_missing_expected_stories(tmp_path):
    text = DATASET.read_text().replace("    - [dashboard]", "    - [dashboard]\n    - [teleport, unicorn]")
    dataset = tmp_path / "dataset.yaml"
    dataset.write_text(text)
    report, thresholds = run(dataset, ModelGateway(ScriptedProvider(SCENARIO)))
    assert report.scores["story_coverage"] < 1.0
    assert ["teleport", "unicorn"] in report.details["missing_stories"]
