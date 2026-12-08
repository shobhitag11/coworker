"""Capability evaluation harness (README section 12.6).

Runs the specification capabilities on an evaluation dataset through the
configured model gateway - no database, sandbox or network other than the
model endpoint - and scores the outputs:

* schema validity               every output parsed into its contract
* question category coverage    discovery asked about the expected topics
* story / AC coverage           expected stories and criteria are present
* source reference validity     every cited document/clarification exists
                                (proxy for hallucinated sources)
* blocking findings             deterministic validators found no blocking issue
* first increment coverage      milestone 1 covers the expected journey

The scripted provider reproduces the recorded scenario and therefore scores
1.0; the harness is meant to be run against a live, approved model endpoint
to compare model or prompt versions.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from coworker_agents import (
    BusinessAnalystAgent,
    CallRecord,
    DiscoveryAgent,
    PlannerAgent,
    SolutionArchitectAgent,
)
from coworker_core.catalogue import load_catalogue
from coworker_core.settings import REPO_ROOT
from coworker_execution import available_templates
from coworker_knowledge import RetrievedPassage, bm25_rank, chunk_text, extract_text, render_untrusted
from coworker_model_gateway import ModelGateway, ModelGatewayError
from coworker_orchestrator.validators import (
    validate_architecture,
    validate_discovery,
    validate_plan,
    validate_requirements,
)


@dataclass
class EvaluationReport:
    dataset: str
    provider: str
    scores: dict[str, float] = field(default_factory=dict)
    details: dict[str, Any] = field(default_factory=dict)
    calls: list[dict[str, Any]] = field(default_factory=list)
    failures: list[str] = field(default_factory=list)

    def passed(self, thresholds: dict[str, float]) -> bool:
        for name, threshold in thresholds.items():
            value = self.scores.get(name)
            if value is None:
                return False
            if name == "blocking_findings":
                if value > threshold:
                    return False
            elif value < threshold:
                return False
        return not self.failures


def _matches(text: str, keywords: list[str]) -> bool:
    lowered = text.lower()
    return all(k.lower() in lowered for k in keywords)


def _coverage(texts: list[str], expected: list[list[str]]) -> tuple[float, list[list[str]]]:
    missing = [kw for kw in expected if not any(_matches(t, kw) for t in texts)]
    return (1.0 - len(missing) / len(expected)) if expected else 1.0, missing


def _reference_material(paths: list[Path], query: str) -> tuple[str, set[str]]:
    passages, citations = [], set()
    for path in paths:
        for chunk in chunk_text(extract_text(path.name, path.read_bytes())):
            passages.append(RetrievedPassage(path.name, chunk.ordinal, chunk.text, 0.0, chunk.injection_suspected))
            citations.add(f"{path.name}#chunk-{chunk.ordinal}")
    scores = bm25_rank(query, [p.text for p in passages])
    ranked = [p for p, _ in sorted(zip(passages, scores, strict=True), key=lambda x: x[1], reverse=True)][:6]
    return render_untrusted(ranked), citations


def _source_refs(value: Any) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    if isinstance(value, dict):
        for key, item in value.items():
            if key == "source_refs" and isinstance(item, list):
                found.extend(r for r in item if isinstance(r, dict))
            else:
                found.extend(_source_refs(item))
    elif isinstance(value, list):
        for item in value:
            found.extend(_source_refs(item))
    return found


def run(dataset_path: Path, gateway: ModelGateway) -> tuple[EvaluationReport, dict[str, float]]:
    dataset = yaml.safe_load(dataset_path.read_text(encoding="utf-8"))
    expected = dataset["expected"]
    report = EvaluationReport(dataset=dataset["name"], provider=gateway.provider.name)

    def recorder(record: CallRecord) -> str:
        report.calls.append({"template": f"{record.template_id}@{record.template_version}", "status": record.status,
                             "model": record.model, "latency_ms": record.latency_ms,
                             "tokens": record.prompt_tokens + record.completion_tokens, "error": record.error})
        return f"eval-{len(report.calls)}"

    project = dataset["project"]
    documents = [REPO_ROOT / p for p in dataset["documents"]]
    reference, citations = _reference_material(documents, project["problem_statement"])
    answers: dict[str, str] = json.loads((REPO_ROOT / dataset["answers_file"]).read_text())
    valid_outputs = attempted = 0
    blocking = 0

    try:
        attempted += 1
        discovery = DiscoveryAgent(gateway, recorder).initial(project=project, reference_material=reference,
                                                              input_refs=[]).output
        valid_outputs += 1
        categories = {q.category for q in discovery.questions}
        expected_categories = set(expected["question_categories"])
        report.scores["question_category_coverage"] = len(categories & expected_categories) / len(expected_categories)
        report.details["questions"] = [q.model_dump() for q in discovery.questions]

        answered = [{"key": q.key, "category": q.category, "question": q.question,
                     "answer": answers.get(q.key, "No further information is available.")}
                    for q in discovery.questions]
        attempted += 1
        refined = DiscoveryAgent(gateway, recorder).refine(
            project=project, current_brief=discovery.brief.model_dump_json(indent=2), answered=answered,
            last_question_key=max((q.key for q in discovery.questions), default="Q-000"), feedback=None,
            reference_material=reference, input_refs=[]).output
        valid_outputs += 1
        blocking += sum(f.severity == "blocking" for f in validate_discovery(refined))

        attempted += 1
        requirements = BusinessAnalystAgent(gateway, recorder).generate(
            brief=refined.brief.model_dump_json(indent=2), answered=answered, reference_material=reference,
            previous=None, feedback=None, input_refs=[]).output
        valid_outputs += 1
        objective_ids = {o.id for o in refined.brief.business_objectives}
        findings = validate_requirements(requirements, objective_ids)
        blocking += sum(f.severity == "blocking" for f in findings)
        story_texts = [f"{s.title} {s.as_a} {s.i_want} {s.so_that}" for s in requirements.stories]
        report.scores["story_coverage"], missing_stories = _coverage(story_texts, expected["stories"])
        report.scores["acceptance_criteria_coverage"], missing_acs = _coverage(
            [a.statement for a in requirements.acceptance_criteria], expected["acceptance_criteria"])
        report.details["missing_stories"], report.details["missing_acceptance_criteria"] = missing_stories, missing_acs

        valid_questions = {q.key for q in discovery.questions}
        refs = _source_refs(refined.model_dump()) + _source_refs(requirements.model_dump())
        objective_and_assumption_ids = objective_ids | {a.id for a in refined.brief.assumptions}
        invalid = [r for r in refs if (r["kind"] == "document" and r["ref"] not in citations)
                   or (r["kind"] == "clarification" and r["ref"] not in valid_questions)
                   or (r["kind"] == "brief" and r["ref"] not in objective_and_assumption_ids)]
        report.scores["source_reference_validity"] = 1.0 - len(invalid) / len(refs) if refs else 1.0
        report.details["invalid_source_refs"] = invalid

        catalogue = load_catalogue()
        attempted += 1
        architecture = SolutionArchitectAgent(gateway, recorder).generate(
            requirements=requirements.model_dump_json(indent=2), catalogue=catalogue.render_for_prompt(),
            constraints=project["constraints"], previous=None, feedback=None, input_refs=[]).output
        valid_outputs += 1
        blocking += sum(f.severity == "blocking" for f in validate_architecture(architecture, requirements, catalogue))

        attempted += 1
        plan = PlannerAgent(gateway, recorder).generate(
            requirements=requirements.model_dump_json(indent=2), architecture=architecture.model_dump_json(indent=2),
            scaffold_templates=", ".join(catalogue.scaffold_templates), autonomous=True, team="", guidance="",
            previous=None, feedback=None,
            input_refs=[]).output
        valid_outputs += 1
        blocking += sum(f.severity == "blocking" for f in validate_plan(plan, requirements, architecture, catalogue,
                                                                        available_templates()))
        first = min(t.milestone_order for t in plan.tasks)
        first_story_keys = {ref for t in plan.tasks if t.milestone_order == first for ref in t.story_refs}
        first_texts = [f"{s.title} {s.i_want}" for s in requirements.stories if s.key in first_story_keys]
        report.scores["first_increment_coverage"], _ = _coverage(
            first_texts, expected["first_increment_story_keywords"])
    except ModelGatewayError as exc:
        report.failures.append(f"{type(exc).__name__}: {exc}")

    report.scores["schema_validity"] = valid_outputs / attempted if attempted else 0.0
    report.scores["blocking_findings"] = float(blocking)
    return report, dataset["thresholds"]
