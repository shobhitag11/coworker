"""Deterministic completeness/traceability validators."""

import copy
import json

import pytest

from coworker_contracts.capabilities import ArchitecturePackage, DeliveryPlan, DiscoveryOutput, RequirementsPackage
from coworker_core.catalogue import load_catalogue
from coworker_execution import available_templates
from coworker_orchestrator.validators import (
    topological_order,
    validate_architecture,
    validate_discovery,
    validate_plan,
    validate_requirements,
)

from ..conftest import SCENARIO


def load(name):
    return json.loads((SCENARIO / "responses" / f"{name}.json").read_text())


@pytest.fixture()
def reqs():
    return load("business_analyst.generate")


def codes(findings, severity="blocking"):
    return {f.code for f in findings if f.severity == severity}


OBJECTIVES = {"OBJ-1", "OBJ-2", "OBJ-3", "OBJ-4", "OBJ-5"}


def test_scenario_packages_have_no_blocking_findings(reqs):
    catalogue = load_catalogue()
    requirements = RequirementsPackage.model_validate(reqs)
    architecture = ArchitecturePackage.model_validate(load("solution_architect.generate"))
    plan = DeliveryPlan.model_validate(load("planner.generate"))
    assert codes(validate_discovery(DiscoveryOutput.model_validate(load("discovery.refine")))) == set()
    assert codes(validate_requirements(requirements, OBJECTIVES)) == set()
    assert codes(validate_architecture(architecture, requirements, catalogue)) == set()
    assert codes(validate_plan(plan, requirements, architecture, catalogue, available_templates())) == set()


def test_assumption_without_source_is_blocking():
    output = load("discovery.refine")
    output["brief"]["assumptions"][0]["source_refs"] = []
    assert "ASSUMPTION_WITHOUT_SOURCE" in codes(validate_discovery(DiscoveryOutput.model_validate(output)))


def test_story_without_acceptance_criteria_is_blocking(reqs):
    reqs["acceptance_criteria"] = [a for a in reqs["acceptance_criteria"] if a["story_ref"] != "US-003"]
    findings = validate_requirements(RequirementsPackage.model_validate(reqs), OBJECTIVES)
    assert "STORY_WITHOUT_AC" in codes(findings)


def test_uncovered_functional_requirement_is_blocking(reqs):
    for story in reqs["stories"]:
        story["requirement_refs"] = [r for r in story["requirement_refs"] if r != "REQ-007"] or ["REQ-001"]
    findings = validate_requirements(RequirementsPackage.model_validate(reqs), OBJECTIVES)
    assert any(f.code == "REQUIREMENT_NOT_COVERED" and "REQ-007" in f.refs for f in findings)


def test_unresolved_references_are_blocking(reqs):
    reqs["stories"][0]["feature_ref"] = "FEAT-099"
    reqs["requirements"][0]["objective_refs"] = ["OBJ-9"]
    found = codes(validate_requirements(RequirementsPackage.model_validate(reqs), OBJECTIVES))
    assert "UNRESOLVED_REF" in found


def test_unapproved_technology_is_blocking(reqs):
    architecture = load("solution_architect.generate")
    architecture["architecture"]["technology_choices"][1]["catalogue_id"] = "django"
    findings = validate_architecture(ArchitecturePackage.model_validate(architecture),
                                     RequirementsPackage.model_validate(reqs), load_catalogue())
    assert "TECHNOLOGY_NOT_APPROVED" in codes(findings)


def test_must_requirement_not_allocated_is_blocking(reqs):
    architecture = load("solution_architect.generate")
    for component in architecture["components"]:
        component["requirement_refs"] = [r for r in component["requirement_refs"] if r != "REQ-005"] or ["REQ-001"]
    findings = validate_architecture(ArchitecturePackage.model_validate(architecture),
                                     RequirementsPackage.model_validate(reqs), load_catalogue())
    assert "REQUIREMENT_NOT_ALLOCATED" in codes(findings)


def _plan_findings(reqs, mutate):
    plan = load("planner.generate")
    mutate(plan)
    return validate_plan(DeliveryPlan.model_validate(plan), RequirementsPackage.model_validate(reqs),
                         ArchitecturePackage.model_validate(load("solution_architect.generate")), load_catalogue(),
                         available_templates())


def test_plan_cycle_is_blocking(reqs):
    def mutate(plan):
        plan["tasks"][1]["depends_on"] = ["TASK-003"]  # TASK-003 already depends on TASK-002
    assert "DEPENDENCY_CYCLE" in codes(_plan_findings(reqs, mutate))


def test_story_without_task_needs_reason(reqs):
    def drop(plan):
        plan["tasks"] = [t for t in plan["tasks"] if "US-008" not in t["story_refs"]]
    assert "STORY_WITHOUT_TASK" in codes(_plan_findings(reqs, drop))

    def explain(plan):
        drop(plan)
        plan["stories_without_tasks"] = [{"story_ref": "US-008", "reason": "descoped by the product owner"}]
    assert "STORY_WITHOUT_TASK" not in codes(_plan_findings(reqs, explain))


def test_untraceable_task_and_unknown_template_are_blocking(reqs):
    def mutate(plan):
        plan["tasks"][0]["scaffold_template"] = "java-spring"
        plan["tasks"][1]["story_refs"], plan["tasks"][1]["technical_refs"] = [], []
    found = codes(_plan_findings(reqs, mutate))
    assert {"SCAFFOLD_TEMPLATE_NOT_APPROVED", "TASK_NOT_TRACEABLE"} <= found


def test_dependency_on_later_milestone_is_blocking(reqs):
    def mutate(plan):
        plan["tasks"][2]["depends_on"] = ["TASK-008"]
    assert "DEPENDENCY_ORDER" in codes(_plan_findings(reqs, mutate))


def test_topological_order():
    assert topological_order({"a": [], "b": ["a"], "c": ["b", "a"]}) == ["a", "b", "c"]
    assert topological_order({"a": ["b"], "b": ["a"]}) is None
    assert copy.deepcopy(topological_order({})) == []


def test_non_functional_must_requirement_can_be_met_by_a_decision_but_functional_needs_a_component(reqs):
    architecture = load("solution_architect.generate")
    catalogue, requirements = load_catalogue(), RequirementsPackage.model_validate(reqs)

    def findings_without(key, decision_keeps_it):
        arch = json.loads(json.dumps(architecture))
        for component in arch["components"]:
            component["requirement_refs"] = [r for r in component["requirement_refs"] if r != key] or ["REQ-001"]
        for decision in arch["decisions"]:
            decision["requirement_refs"] = [r for r in decision["requirement_refs"] if r != key]
        if decision_keeps_it:
            arch["decisions"][0]["requirement_refs"].append(key)
        return validate_architecture(ArchitecturePackage.model_validate(arch), requirements, catalogue)

    assert "REQUIREMENT_NOT_ALLOCATED" in codes(findings_without("NFR-002", False))       # nowhere: blocking
    assert "REQUIREMENT_NOT_ALLOCATED" not in codes(findings_without("NFR-002", True))    # an ADR covers it
    assert "REQUIREMENT_NOT_ALLOCATED" in codes(findings_without("REQ-005", True))        # functional: component required
