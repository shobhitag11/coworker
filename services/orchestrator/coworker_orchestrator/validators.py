"""Deterministic completeness and traceability validators.

These implement the coverage rules from README sections 5.3, 6 and 8 (Phase 2
exit criteria) as code, so the result does not depend on the model "saying"
that its output is complete. A finding with severity ``blocking`` prevents the
corresponding approval from being granted.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable

from coworker_contracts.capabilities import ArchitecturePackage, DeliveryPlan, DiscoveryOutput, RequirementsPackage
from coworker_contracts.team import PHASES, REQUIRED_CAPABILITIES, ChangeAnalysis, TeamPlan
from coworker_core.catalogue import TechnologyCatalogue
from coworker_execution.scans import Finding


def _duplicates(keys: Iterable[str]) -> list[str]:
    return sorted(k for k, n in Counter(keys).items() if n > 1)


def _blocking(code: str, message: str, refs: list[str] | None = None) -> Finding:
    return Finding(code, "blocking", message, refs or [])


def _warning(code: str, message: str, refs: list[str] | None = None) -> Finding:
    return Finding(code, "warning", message, refs or [])


# --------------------------------------------------------------------------- discovery


def validate_discovery(output: DiscoveryOutput) -> list[Finding]:
    findings: list[Finding] = []
    brief = output.brief
    for dup in _duplicates(q.key for q in output.questions):
        findings.append(_blocking("DUPLICATE_KEY", f"question key {dup} is used more than once", [dup]))
    for dup in _duplicates(o.id for o in brief.business_objectives):
        findings.append(_blocking("DUPLICATE_KEY", f"objective id {dup} is used more than once", [dup]))
    for assumption in brief.assumptions:
        if not assumption.source_refs:
            findings.append(_blocking(
                "ASSUMPTION_WITHOUT_SOURCE",
                f"{assumption.id} has no source reference; assumptions must state what they are based on",
                [assumption.id],
            ))
    for issue in brief.open_issues:
        if issue.blocking:
            findings.append(_blocking("BLOCKING_OPEN_ISSUE", f"{issue.id} is a blocking open issue: "
                                      f"{issue.description}", [issue.id]))
    if not brief.success_measures:
        findings.append(_warning("NO_SUCCESS_MEASURES", "the brief has no success measures"))
    return findings


# --------------------------------------------------------------------------- requirements


def validate_requirements(pkg: RequirementsPackage, objective_ids: set[str]) -> list[Finding]:
    findings: list[Finding] = []
    req_keys = {r.key for r in pkg.requirements}
    epic_keys = {e.key for e in pkg.epics}
    feature_keys = {f.key for f in pkg.features}
    story_keys = {s.key for s in pkg.stories}

    for label, keys in (("requirement", [r.key for r in pkg.requirements]), ("epic", [e.key for e in pkg.epics]),
                        ("feature", [f.key for f in pkg.features]), ("story", [s.key for s in pkg.stories]),
                        ("acceptance criterion", [a.key for a in pkg.acceptance_criteria])):
        for dup in _duplicates(keys):
            findings.append(_blocking("DUPLICATE_KEY", f"{label} key {dup} is used more than once", [dup]))

    for req in pkg.requirements:
        for ref in req.objective_refs:
            if ref not in objective_ids:
                findings.append(_blocking("UNRESOLVED_REF", f"{req.key} references unknown objective {ref}",
                                          [req.key]))
        if req.type == "functional" and not req.objective_refs:
            findings.append(_warning("NO_OBJECTIVE", f"{req.key} is not linked to a business objective", [req.key]))
    for epic in pkg.epics:
        for ref in set(epic.requirement_refs) - req_keys:
            findings.append(_blocking("UNRESOLVED_REF", f"{epic.key} references unknown requirement {ref}",
                                      [epic.key]))
    for feature in pkg.features:
        if feature.epic_ref not in epic_keys:
            findings.append(_blocking("UNRESOLVED_REF", f"{feature.key} references unknown EPIC {feature.epic_ref}",
                                      [feature.key]))
        for ref in set(feature.requirement_refs) - req_keys:
            findings.append(_blocking("UNRESOLVED_REF", f"{feature.key} references unknown requirement {ref}",
                                      [feature.key]))
    for story in pkg.stories:
        if story.feature_ref not in feature_keys:
            findings.append(_blocking("UNRESOLVED_REF", f"{story.key} references unknown feature "
                                      f"{story.feature_ref}", [story.key]))
        for ref in set(story.requirement_refs) - req_keys:
            findings.append(_blocking("UNRESOLVED_REF", f"{story.key} references unknown requirement {ref}",
                                      [story.key]))

    ac_by_story: Counter[str] = Counter()
    for ac in pkg.acceptance_criteria:
        if ac.story_ref not in story_keys:
            findings.append(_blocking("UNRESOLVED_REF", f"{ac.key} references unknown story {ac.story_ref}",
                                      [ac.key]))
        else:
            ac_by_story[ac.story_ref] += 1
        story_number = ac.story_ref.split("-")[1]
        if ac.key.split("-")[1] != story_number:
            findings.append(_warning("AC_KEY_MISMATCH", f"{ac.key} does not follow AC-{story_number}-n for "
                                     f"{ac.story_ref}", [ac.key]))
    for story in pkg.stories:
        if ac_by_story[story.key] == 0:
            findings.append(_blocking("STORY_WITHOUT_AC", f"{story.key} has no acceptance criteria", [story.key]))

    referenced = {ref for s in pkg.stories for ref in s.requirement_refs}
    for req in pkg.requirements:
        if req.priority != "wont" and req.key not in referenced:
            severity = _blocking if req.type == "functional" else _warning
            findings.append(severity("REQUIREMENT_NOT_COVERED",
                                     f"{req.key} is not covered by any user story", [req.key]))
    return findings


# --------------------------------------------------------------------------- architecture


def validate_architecture(pkg: ArchitecturePackage, requirements: RequirementsPackage,
                          catalogue: TechnologyCatalogue) -> list[Finding]:
    findings: list[Finding] = []
    req_keys = {r.key for r in requirements.requirements}
    story_keys = {s.key for s in requirements.stories}
    adr_keys = {d.key for d in pkg.decisions}

    for dup in _duplicates(c.key for c in pkg.components):
        findings.append(_blocking("DUPLICATE_KEY", f"component key {dup} is used more than once", [dup]))
    for dup in _duplicates(d.key for d in pkg.decisions):
        findings.append(_blocking("DUPLICATE_KEY", f"ADR key {dup} is used more than once", [dup]))

    for choice in pkg.architecture.technology_choices:
        if choice.catalogue_id not in catalogue.entries:
            findings.append(_blocking("TECHNOLOGY_NOT_APPROVED",
                                      f"'{choice.catalogue_id}' ({choice.area}) is not in the approved "
                                      f"technology catalogue", [pkg.architecture.key]))
        if choice.adr_ref and choice.adr_ref not in adr_keys:
            findings.append(_blocking("UNRESOLVED_REF", f"technology choice '{choice.catalogue_id}' references "
                                      f"unknown {choice.adr_ref}", [pkg.architecture.key]))

    for ref in set(pkg.architecture.requirement_refs) - req_keys:
        findings.append(_blocking("UNRESOLVED_REF", f"{pkg.architecture.key} references unknown requirement {ref}",
                                  [pkg.architecture.key]))
    component_refs: set[str] = set()
    for component in pkg.components:
        for ref in set(component.requirement_refs) - req_keys:
            findings.append(_blocking("UNRESOLVED_REF", f"{component.key} references unknown requirement {ref}",
                                      [component.key]))
        component_refs.update(component.requirement_refs)
    for ref in set(pkg.data_model.requirement_refs) - req_keys:
        findings.append(_blocking("UNRESOLVED_REF", f"{pkg.data_model.key} references unknown requirement {ref}",
                                  [pkg.data_model.key]))
    for decision in pkg.decisions:
        for ref in set(decision.requirement_refs) - req_keys:
            findings.append(_blocking("UNRESOLVED_REF", f"{decision.key} references unknown requirement {ref}",
                                      [decision.key]))
    decision_refs = {ref for d in pkg.decisions for ref in d.requirement_refs}
    for req in requirements.requirements:
        if req.priority != "must" or req.key in component_refs:
            continue
        if req.type == "non_functional":
            # Cross-cutting qualities (security, audit, performance) are often addressed by an architecture decision
            # rather than one component, so a decision that references the requirement satisfies it.
            if req.key not in decision_refs:
                findings.append(_blocking(
                    "REQUIREMENT_NOT_ALLOCATED",
                    f"{req.key} (must, non-functional) is not addressed: list it in a component's requirement_refs "
                    f"or in the requirement_refs of an architecture decision (ADR) that explains how it is met",
                    [req.key]))
        else:
            findings.append(_blocking("REQUIREMENT_NOT_ALLOCATED",
                                      f"{req.key} (must) is not allocated to any component", [req.key]))

    endpoint_story_refs: set[str] = set()
    seen_endpoints: set[tuple[str, str]] = set()
    for endpoint in pkg.api_specification.endpoints:
        signature = (endpoint.method, endpoint.path)
        if signature in seen_endpoints:
            findings.append(_blocking("DUPLICATE_ENDPOINT", f"{endpoint.method} {endpoint.path} is defined twice",
                                      [pkg.api_specification.key]))
        seen_endpoints.add(signature)
        for ref in set(endpoint.story_refs) - story_keys:
            findings.append(_blocking("UNRESOLVED_REF", f"{endpoint.method} {endpoint.path} references unknown "
                                      f"story {ref}", [pkg.api_specification.key]))
        endpoint_story_refs.update(endpoint.story_refs)
    for story in requirements.stories:
        if story.priority == "must" and story.key not in endpoint_story_refs:
            findings.append(_warning("STORY_WITHOUT_ENDPOINT", f"{story.key} is not served by any API endpoint",
                                     [story.key]))

    workflow = pkg.workflow
    states = set(workflow.states)
    if workflow.initial_state not in states:
        findings.append(_blocking("WORKFLOW_INVALID", f"initial state {workflow.initial_state} is not declared",
                                  [workflow.key]))
    for t in workflow.transitions:
        for state in (t.from_state, t.to_state):
            if state not in states:
                findings.append(_blocking("WORKFLOW_INVALID", f"transition uses undeclared state {state}",
                                          [workflow.key]))
    for ref in set(workflow.story_refs) - story_keys:
        findings.append(_blocking("UNRESOLVED_REF", f"{workflow.key} references unknown story {ref}",
                                  [workflow.key]))
    if "flowchart" not in pkg.architecture.diagram_mermaid and "graph" not in pkg.architecture.diagram_mermaid:
        findings.append(_warning("DIAGRAM_FORMAT", "architecture diagram is not a Mermaid flowchart",
                                 [pkg.architecture.key]))
    return findings


# --------------------------------------------------------------------------- plan


def topological_order(tasks: dict[str, list[str]]) -> list[str] | None:
    """Kahn's algorithm; returns None when the dependency graph has a cycle."""
    indegree = {key: sum(1 for d in deps if d in tasks) for key, deps in tasks.items()}
    ready = sorted(k for k, n in indegree.items() if n == 0)
    order: list[str] = []
    while ready:
        current = ready.pop(0)
        order.append(current)
        for key, deps in sorted(tasks.items()):
            if current in deps:
                indegree[key] -= 1
                if indegree[key] == 0:
                    ready.append(key)
                    ready.sort()
    return order if len(order) == len(tasks) else None


def validate_plan(plan: DeliveryPlan, requirements: RequirementsPackage, architecture: ArchitecturePackage,
                  catalogue: TechnologyCatalogue, available_templates: list[str],
                  agent_keys: set[str] | None = None) -> list[Finding]:
    findings: list[Finding] = []
    story_keys = {s.key for s in requirements.stories}
    ac_story = {a.key: a.story_ref for a in requirements.acceptance_criteria}
    technical_keys = {d.key for d in architecture.decisions} | {
        r.key for r in requirements.requirements if r.type == "non_functional"
    }
    task_by_key = {t.key: t for t in plan.tasks}

    for dup in _duplicates(t.key for t in plan.tasks):
        findings.append(_blocking("DUPLICATE_KEY", f"task key {dup} is used more than once", [dup]))
    if agent_keys:
        for task in plan.tasks:
            if task.assignee_ref and task.assignee_ref not in agent_keys:
                findings.append(_blocking("UNRESOLVED_REF", f"{task.key} is assigned to unknown agent "
                                          f"{task.assignee_ref}", [task.key]))
            elif not task.assignee_ref and task.kind != "scaffold":
                findings.append(_warning("TASK_UNASSIGNED", f"{task.key} has no assignee; it will go to an engineer",
                                         [task.key]))

    for task in plan.tasks:
        if not task.story_refs and not task.technical_refs:
            findings.append(_blocking("TASK_NOT_TRACEABLE", f"{task.key} traces to no story, ADR or NFR",
                                      [task.key]))
        for ref in set(task.story_refs) - story_keys:
            findings.append(_blocking("UNRESOLVED_REF", f"{task.key} references unknown story {ref}", [task.key]))
        for ref in set(task.technical_refs) - technical_keys:
            findings.append(_blocking("UNRESOLVED_REF", f"{task.key} references unknown ADR/NFR {ref}",
                                      [task.key]))
        for ref in task.acceptance_criterion_refs:
            if ref not in ac_story:
                findings.append(_blocking("UNRESOLVED_REF", f"{task.key} references unknown criterion {ref}",
                                          [task.key]))
            elif ac_story[ref] not in task.story_refs:
                findings.append(_warning("AC_STORY_MISMATCH", f"{task.key} covers {ref} but not its story "
                                         f"{ac_story[ref]}", [task.key]))
        for dep in task.depends_on:
            if dep not in task_by_key:
                findings.append(_blocking("UNRESOLVED_REF", f"{task.key} depends on unknown task {dep}",
                                          [task.key]))
            elif task_by_key[dep].milestone_order > task.milestone_order:
                findings.append(_blocking("DEPENDENCY_ORDER", f"{task.key} (milestone {task.milestone_order}) "
                                          f"depends on {dep} from a later milestone", [task.key]))
        if task.kind == "scaffold":
            if not task.scaffold_template:
                findings.append(_blocking("SCAFFOLD_TEMPLATE_MISSING", f"{task.key} is a scaffold task without "
                                          f"scaffold_template", [task.key]))
            elif (task.scaffold_template not in catalogue.scaffold_templates
                  or task.scaffold_template not in available_templates):
                findings.append(_blocking("SCAFFOLD_TEMPLATE_NOT_APPROVED",
                                          f"{task.key} uses unknown template {task.scaffold_template}", [task.key]))

    graph = {t.key: [d for d in t.depends_on if d in task_by_key] for t in plan.tasks}
    if topological_order(graph) is None:
        findings.append(_blocking("DEPENDENCY_CYCLE", "task dependencies contain a cycle"))

    covered = {ref for t in plan.tasks for ref in t.story_refs}
    explained = {s.story_ref for s in plan.stories_without_tasks}
    for story in requirements.stories:
        if story.key not in covered and story.key not in explained:
            findings.append(_blocking("STORY_WITHOUT_TASK", f"{story.key} has no implementation task and no "
                                      f"stated reason", [story.key]))

    first_milestone = min((t.milestone_order for t in plan.tasks), default=1)
    first = [t for t in plan.tasks if t.milestone_order == first_milestone]
    if not any(t.kind == "scaffold" for t in first):
        findings.append(_blocking("NO_SCAFFOLD_TASK", "the first milestone has no scaffold task"))
    return findings


def has_blocking(findings: Iterable[Finding]) -> bool:
    return any(f.severity == "blocking" for f in findings)


# --------------------------------------------------------------------------- team


def validate_team(plan: TeamPlan) -> list[Finding]:
    findings: list[Finding] = []
    keys = [a.key for a in plan.agents]
    for dup in _duplicates(keys):
        findings.append(_blocking("DUPLICATE_KEY", f"agent key {dup} is used more than once", [dup]))
    if keys and keys[0] != "AGT-001":
        findings.append(_warning("KEY_ORDER", "agent keys should start at AGT-001"))
    capabilities = {a.capability for a in plan.agents}
    for needed in REQUIRED_CAPABILITIES:
        if needed not in capabilities:
            findings.append(_blocking("MISSING_CAPABILITY", f"the team has no '{needed}' agent"))
    for dup in _duplicates(a.name for a in plan.agents):
        findings.append(_blocking("DUPLICATE_NAME", f"two agents are called {dup}"))
    known = set(keys)
    refs = [t.ref for t in plan.tickets]
    for dup in _duplicates(refs):
        findings.append(_blocking("DUPLICATE_KEY", f"ticket ref {dup} is used more than once", [dup]))
    for ticket in plan.tickets:
        if ticket.assignee not in known:
            findings.append(_blocking("UNRESOLVED_REF", f"{ticket.ref} is assigned to unknown agent {ticket.assignee}",
                                      [ticket.ref]))
        for dep in ticket.depends_on:
            if dep not in refs or dep == ticket.ref:
                findings.append(_blocking("UNRESOLVED_REF", f"{ticket.ref} depends on unknown ticket {dep}",
                                          [ticket.ref]))
    graph = {t.ref: [d for d in t.depends_on if d in refs and d != t.ref] for t in plan.tickets}
    if topological_order(graph) is None:
        findings.append(_blocking("DEPENDENCY_CYCLE", "kickoff ticket dependencies contain a cycle"))
    phases = {t.phase for t in plan.tickets}
    for phase in PHASES:
        if phase not in phases:
            findings.append(_blocking("PHASE_WITHOUT_TICKETS", f"no kickoff ticket for the '{phase}' phase"))
    capability_of = {a.key: a.capability for a in plan.agents}
    for agent in plan.agents:
        if not any(t.assignee == agent.key for t in plan.tickets):
            findings.append(_warning("AGENT_WITHOUT_TICKETS", f"{agent.key} {agent.name} has no kickoff tickets",
                                     [agent.key]))
    for ticket in plan.tickets:
        if capability_of.get(ticket.assignee) == "engineering" and ticket.phase not in ("build", "testing", "release"):
            findings.append(_warning("ENGINEER_OUTSIDE_BUILD", f"{ticket.ref} gives an engineer a '{ticket.phase}' task",
                                     [ticket.ref]))
    return findings


# --------------------------------------------------------------------------- change


def validate_change(analysis: ChangeAnalysis, *, existing_requirements: set[str], existing_stories: set[str],
                    existing_features: set[str], existing_tasks: set[str], agent_keys: set[str]) -> list[Finding]:
    findings: list[Finding] = []
    new_req = {r.key for r in analysis.requirements}
    for key in new_req & existing_requirements:
        findings.append(_blocking("KEY_COLLISION", f"new requirement {key} reuses an existing key", [key]))
    req_keys = existing_requirements | new_req
    story_keys = {s.key for s in analysis.stories}
    for dup in _duplicates(s.key for s in analysis.stories):
        findings.append(_blocking("DUPLICATE_KEY", f"story {dup} appears twice", [dup]))
    for story in analysis.stories:
        if story.feature_ref not in existing_features:
            findings.append(_blocking("UNRESOLVED_REF", f"{story.key} references unknown feature {story.feature_ref}",
                                      [story.key]))
        for ref in set(story.requirement_refs) - req_keys:
            findings.append(_blocking("UNRESOLVED_REF", f"{story.key} references unknown requirement {ref}",
                                      [story.key]))
    all_stories = existing_stories | story_keys
    covered = set()
    for ac in analysis.acceptance_criteria:
        if ac.story_ref not in all_stories:
            findings.append(_blocking("UNRESOLVED_REF", f"{ac.key} references unknown story {ac.story_ref}", [ac.key]))
        covered.add(ac.story_ref)
    for story in analysis.stories:
        if story.key not in covered:
            findings.append(_blocking("STORY_WITHOUT_AC", f"{story.key} has no acceptance criteria", [story.key]))
    task_keys = {t.key for t in analysis.tasks}
    for key in task_keys & existing_tasks:
        findings.append(_blocking("KEY_COLLISION", f"new task {key} reuses an existing task key", [key]))
    for dup in _duplicates(t.key for t in analysis.tasks):
        findings.append(_blocking("DUPLICATE_KEY", f"task {dup} appears twice", [dup]))
    for task in analysis.tasks:
        if not task.story_refs:
            findings.append(_blocking("TASK_NOT_TRACEABLE", f"{task.key} traces to no story", [task.key]))
        for ref in set(task.story_refs) - all_stories:
            findings.append(_blocking("UNRESOLVED_REF", f"{task.key} references unknown story {ref}", [task.key]))
        for dep in task.depends_on:
            if dep not in task_keys and dep not in existing_tasks:
                findings.append(_blocking("UNRESOLVED_REF", f"{task.key} depends on unknown task {dep}", [task.key]))
        if task.kind == "scaffold":
            findings.append(_blocking("SCAFFOLD_IN_CHANGE", f"{task.key} is a scaffold task; a change cannot re-scaffold",
                                      [task.key]))
        if task.assignee_ref and agent_keys and task.assignee_ref not in agent_keys:
            findings.append(_blocking("UNRESOLVED_REF", f"{task.key} is assigned to unknown agent {task.assignee_ref}",
                                      [task.key]))
        elif agent_keys and not task.assignee_ref:
            findings.append(_warning("TASK_UNASSIGNED", f"{task.key} has no assignee; it will go to an engineer",
                                     [task.key]))
    graph = {t.key: [d for d in t.depends_on if d in task_keys] for t in analysis.tasks}
    if topological_order(graph) is None:
        findings.append(_blocking("DEPENDENCY_CYCLE", "change task dependencies contain a cycle"))
    covered_by_tasks = {ref for t in analysis.tasks for ref in t.story_refs}
    for story in analysis.stories:
        if story.key not in covered_by_tasks:
            findings.append(_blocking("STORY_WITHOUT_TASK", f"{story.key} has no implementation task", [story.key]))
    return findings
