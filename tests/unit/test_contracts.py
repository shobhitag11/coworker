"""Contract tests: published JSON Schemas match the code, and every recorded
capability response satisfies its contract."""

import json

import pytest

from coworker_contracts import ARTEFACT_MODELS, CAPABILITY_OUTPUT_MODELS
from coworker_contracts.artefacts import KEY_PATTERNS
from coworker_core.settings import REPO_ROOT

from ..conftest import SCENARIO

CONTRACTS = REPO_ROOT / "contracts"


@pytest.mark.parametrize("name,model", sorted(ARTEFACT_MODELS.items()))
def test_artefact_schema_export_is_current(name, model):
    exported = json.loads((CONTRACTS / "artefacts" / f"{name}.schema.json").read_text())
    assert exported == model.model_json_schema(), "run `make contracts` to refresh the schema exports"


@pytest.mark.parametrize("name,model", sorted(CAPABILITY_OUTPUT_MODELS.items()))
def test_capability_schema_export_is_current(name, model):
    exported = json.loads((CONTRACTS / "artefacts" / "capabilities" / f"{name}.schema.json").read_text())
    assert exported == model.model_json_schema()


def test_every_artefact_type_has_a_key_pattern():
    assert set(ARTEFACT_MODELS) <= set(KEY_PATTERNS)


TEMPLATE_MODELS = {
    "discovery.initial": "DiscoveryOutput", "discovery.refine": "DiscoveryOutput",
    "discovery.autonomous": "DiscoveryOutput", "delivery_lead.form_team": "TeamPlan",
    "reviewer.review": "AgentReviewNotes", "change_analyst.analyse": "ChangeAnalysis",
    "business_analyst.generate": "RequirementsPackage", "solution_architect.generate": "ArchitecturePackage",
    "planner.generate": "DeliveryPlan", "engineering.implement_task": "FileChangeSet", "qa.generate": "QaOutput",
    "documentation.generate": "DocumentationOutput",
}


@pytest.mark.parametrize("path", sorted((SCENARIO / "responses").glob("*.json")), ids=lambda p: p.stem)
def test_recorded_responses_satisfy_contracts(path):
    from coworker_model_gateway import ModelRequest, ScriptedProvider

    template, _, key = path.stem.partition("__")
    request = ModelRequest(template, "1", "h", [], "x", {}, scenario_key=key or None)
    response = ScriptedProvider(SCENARIO).complete(request)
    CAPABILITY_OUTPUT_MODELS[TEMPLATE_MODELS[template]].model_validate_json(response.text)
