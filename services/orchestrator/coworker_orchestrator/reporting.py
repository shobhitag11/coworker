"""Traceability matrix and Digital Co-worker metrics (README section 11).

Every figure is computed from stored records; nothing is estimated. Metrics
that need a human baseline (e.g. pilot business metrics) are not computed
here.
"""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from coworker_contracts.enums import ArtefactType, ProjectState
from coworker_core.db import AgentExecution, Approval, Artefact, ArtefactVersion, Job, Project, QualityGateResult

from . import artefact_store as store

A = ArtefactType


def download_readiness(session: Session, project: Project, release_tags: list[str]) -> dict[str, Any]:
    """Is the current build good enough to hand over? ``ready`` only when everything went smoothly:
    released and approved, every test passing, all quality gates and scans passing, no open defects.
    Earlier released versions stay downloadable by version; this is about the latest code."""
    reasons: list[str] = []
    version = f"0.{project.increment}.0"
    if project.state not in (ProjectState.RELEASE_READY, ProjectState.CLOSED):
        reasons.append("The build is not finished yet." if project.state != ProjectState.FAILED else "The build failed.")
        if project.state in (ProjectState.BLOCKED, ProjectState.FAILED) and project.status_reason:
            reasons.append(project.status_reason[:300])
    else:
        if f"v{version}" not in release_tags:
            reasons.append(f"Version {version} has not been released.")
        executions = sorted(store.contents(session, project.id, A.TEST_EXECUTION), key=lambda e: int(e["key"].split("-")[1]))
        latest = executions[-1] if executions else None
        if latest is None:
            reasons.append("No test run is recorded.")
        else:
            if latest["failed"] or latest["errors"] or not latest["passed"]:
                reasons.append(f"Tests are not all passing ({latest['passed']} passed, {latest['failed']} failed, "
                               f"{latest['errors']} errors).")
            failing = [g["gate"] for g in latest["gates"] if not g["passed"]]
            if failing:
                reasons.append("Quality or security checks failed: " + ", ".join(failing) + ".")
        e2e = session.scalar(select(QualityGateResult).where(QualityGateResult.project_id == project.id,
                                                             QualityGateResult.gate == "E2E_VERIFICATION")
                             .order_by(QualityGateResult.created_at.desc()).limit(1))
        if e2e is not None and not e2e.passed:
            reasons.append("The end-to-end verification of the running application did not pass.")
        open_defects = [d["key"] for d in store.contents(session, project.id, A.DEFECT) if d["status"] in {"open", "unresolved"}]
        if open_defects:
            reasons.append("Open defects: " + ", ".join(open_defects) + ".")
    return {"ready": not reasons, "version": version, "reasons": reasons,
            "released_versions": [t[1:] for t in release_tags]}


def traceability_matrix(session: Session, project_id: str) -> dict[str, Any]:
    """Requirement -> story -> acceptance criterion -> task -> source change -> test case -> latest result."""
    requirements = store.contents(session, project_id, A.REQUIREMENT)
    stories = store.contents(session, project_id, A.USER_STORY)
    criteria = store.contents(session, project_id, A.ACCEPTANCE_CRITERION)
    tasks = store.contents(session, project_id, A.ENGINEERING_TASK)
    changes = store.contents(session, project_id, A.SOURCE_CHANGE)
    cases = store.contents(session, project_id, A.TEST_CASE)
    executions = sorted(store.contents(session, project_id, A.TEST_EXECUTION),
                        key=lambda e: int(e["key"].split("-")[1]))
    latest = executions[-1] if executions else None
    outcome_by_case: dict[str, str] = {}
    if latest:
        for result in latest["results"]:
            if result["test_case_ref"]:
                previous = outcome_by_case.get(result["test_case_ref"])
                if previous in (None, "passed"):
                    outcome_by_case[result["test_case_ref"]] = result["outcome"]

    stories_by_req: dict[str, list[str]] = defaultdict(list)
    for story in stories:
        for ref in story["requirement_refs"]:
            stories_by_req[ref].append(story["key"])
    acs_by_story: dict[str, list[str]] = defaultdict(list)
    for criterion in criteria:
        acs_by_story[criterion["story_ref"]].append(criterion["key"])
    tasks_by_story: dict[str, list[str]] = defaultdict(list)
    for task in tasks:
        for ref in task["story_refs"]:
            tasks_by_story[ref].append(task["key"])
    changes_by_task: dict[str, list[str]] = defaultdict(list)
    for change in changes:
        if change.get("task_ref"):
            changes_by_task[change["task_ref"]].append(change["key"])
    cases_by_ac: dict[str, list[str]] = defaultdict(list)
    for case in cases:
        for ref in case["acceptance_criterion_refs"]:
            cases_by_ac[ref].append(case["key"])

    rows = []
    for requirement in requirements:
        for story_key in stories_by_req.get(requirement["key"], []) or [None]:
            ac_keys = acs_by_story.get(story_key, []) if story_key else []
            task_keys = tasks_by_story.get(story_key, []) if story_key else []
            for ac_key in ac_keys or [None]:
                case_keys = cases_by_ac.get(ac_key, []) if ac_key else []
                rows.append({
                    "requirement": requirement["key"], "story": story_key, "acceptance_criterion": ac_key,
                    "tasks": task_keys,
                    "source_changes": sorted({c for t in task_keys for c in changes_by_task.get(t, [])}),
                    "test_cases": case_keys,
                    "test_outcomes": {k: outcome_by_case.get(k, "not run") for k in case_keys},
                })

    def pct(numerator: int, denominator: int) -> float | None:
        return round(100.0 * numerator / denominator, 1) if denominator else None

    ac_with_tests = sum(1 for c in criteria if cases_by_ac.get(c["key"]))
    in_scope_acs = {ref for case in cases for ref in case["acceptance_criterion_refs"]}
    return {
        "rows": rows,
        "coverage": {
            "requirements_with_stories_pct": pct(sum(1 for r in requirements if stories_by_req.get(r["key"])),
                                                 len(requirements)),
            "stories_with_acceptance_criteria_pct": pct(sum(1 for s in stories if acs_by_story.get(s["key"])),
                                                        len(stories)),
            "stories_with_tasks_pct": pct(sum(1 for s in stories if tasks_by_story.get(s["key"])), len(stories)),
            "acceptance_criteria_with_tests_pct": pct(ac_with_tests, len(criteria)),
            "in_scope_acceptance_criteria_passing_pct": pct(
                sum(1 for ac in in_scope_acs
                    if cases_by_ac.get(ac) and all(outcome_by_case.get(k) == "passed" for k in cases_by_ac[ac])),
                len(in_scope_acs)),
        },
        "latest_test_execution": latest["key"] if latest else None,
    }


def coworker_metrics(session: Session, project_id: str) -> dict[str, Any]:
    trace = traceability_matrix(session, project_id)
    gate_rows = list(session.scalars(select(QualityGateResult).where(QualityGateResult.project_id == project_id)))
    builds = [g for g in gate_rows if g.gate == "BUILD"]
    executions = store.contents(session, project_id, A.TEST_EXECUTION)
    latest = max(executions, key=lambda e: int(e["key"].split("-")[1])) if executions else None
    total_tests = (latest["passed"] + latest["failed"] + latest["errors"]) if latest else 0

    stories = store.list_artefacts(session, project_id, [A.USER_STORY])
    human_edited_stories = 0
    for story in stories:
        edited = session.scalar(select(func.count()).select_from(ArtefactVersion).where(
            ArtefactVersion.artefact_id == story.id, ArtefactVersion.created_by_type == "user"))
        human_edited_stories += 1 if edited else 0

    decided = list(session.scalars(select(Approval).where(Approval.project_id == project_id,
                                                          Approval.decided_at.is_not(None))))
    human_edits = session.scalar(
        select(func.count()).select_from(ArtefactVersion)
        .join_from(ArtefactVersion, Artefact, ArtefactVersion.artefact_id == Artefact.id)
        .where(Artefact.project_id == project_id, ArtefactVersion.created_by_type == "user")
    ) or 0

    stage_rows = session.execute(
        select(AgentExecution.capability, func.count(), func.sum(AgentExecution.prompt_tokens),
               func.sum(AgentExecution.completion_tokens), func.sum(AgentExecution.latency_ms))
        .where(AgentExecution.project_id == project_id).group_by(AgentExecution.capability)
    ).all()
    job_rows = session.execute(
        select(Job.job_type, Job.started_at, Job.finished_at).where(Job.project_id == project_id,
                                                                     Job.finished_at.is_not(None))
    ).all()
    elapsed: dict[str, float] = defaultdict(float)
    for job_type, started, finished in job_rows:
        if started and finished:
            elapsed[job_type] += (finished - started).total_seconds()

    unresolved_security = 0
    if latest:
        latest_qa = max((g for g in gate_rows if g.gate == "QA_GATES"), key=lambda g: g.created_at, default=None)
        if latest_qa:
            unresolved_security = sum(1 for f in latest_qa.findings if f["severity"] == "blocking" and (
                f["code"].startswith("SAST_") or f["code"].startswith("SECRET") or f["code"].startswith("DEPENDENCY")))

    return {
        "traceability_coverage": trace["coverage"],
        "story_acceptance_rate_pct": (round(100.0 * (len(stories) - human_edited_stories) / len(stories), 1)
                                      if stories else None),
        "build_success_rate_pct": (round(100.0 * sum(1 for b in builds if b.passed) / len(builds), 1)
                                   if builds else None),
        "test_pass_rate_pct": round(100.0 * latest["passed"] / total_tests, 1) if latest and total_tests else None,
        "human_interventions": {
            "approval_decisions": len(decided),
            "changes_requested": sum(1 for a in decided if a.status == "CHANGES_REQUESTED"),
            "rejections": sum(1 for a in decided if a.status == "REJECTED"),
            "artefact_edits": human_edits,
        },
        "cost_and_latency_by_capability": [
            {"capability": cap, "model_calls": calls, "prompt_tokens": int(pt or 0),
             "completion_tokens": int(ct or 0), "model_latency_ms": int(lat or 0)}
            for cap, calls, pt, ct, lat in stage_rows
        ],
        "elapsed_seconds_by_stage": {k: round(v, 1) for k, v in elapsed.items()},
        "unresolved_security_findings": unresolved_security,
    }


def handover_report(session: Session, project) -> str:
    """Markdown handover report built only from recorded data: use case, team, work, quality, releases, open items."""
    from coworker_core.db import Ticket

    from . import tickets as ticketing

    pid = project.id
    lines = [f"# Handover report - {project.name}", "",
             f"- Project: **{project.key}**   State: **{project.state}**   Mode: {project.autonomy}",
             f"- Current increment: {project.increment} (version 0.{project.increment}.0)", "",
             "## Use case", "", project.problem_statement, ""]
    agents = ticketing.roster(session, pid)
    load = ticketing.workload(session, pid)
    if agents:
        lines += ["## Delivery team", "", "| Agent | Role | Capability | Tickets (done / total) |", "|---|---|---|---|"]
        for a in agents:
            counts = load.get(a.id, {})
            lines.append(f"| {a.name} ({a.key}) | {a.role} | {a.capability} | {counts.get('DONE', 0)} / {sum(counts.values())} |")
        lines.append("")
    status_counts = ticketing.counts_by_status(session, pid)
    if status_counts:
        summary = ", ".join(f"{k.replace('_', ' ').title()}: {v}" for k, v in sorted(status_counts.items()))
        lines += ["## Work tracked", "", summary, ""]
    changes = list(session.scalars(select(Ticket).where(Ticket.project_id == pid, Ticket.type == "change")
                                   .order_by(Ticket.number)))
    if changes:
        lines += ["## Change requests", "", "| Ticket | Title | Status | Version |", "|---|---|---|---|"]
        lines += [f"| {c.key} | {c.title} | {c.status.replace('_', ' ').title()} | 0.{c.increment}.0 |" for c in changes]
        lines.append("")
    trace = traceability_matrix(session, pid)
    cov = trace["coverage"]
    lines += ["## Quality evidence", ""]
    executions = store.contents(session, pid, A.TEST_EXECUTION)
    if executions:
        latest = max(executions, key=lambda e: int(e["key"].split("-")[1]))
        lines.append(f"- Latest test execution {latest['key']} at commit `{latest['commit_sha'][:10]}`: "
                     f"{latest['passed']} passed, {latest['failed']} failed, {latest['errors']} errors.")
        lines += [f"- Gate {g['gate']}: {'pass' if g['passed'] else 'FAIL'} - {g['summary']}" for g in latest["gates"]]
    lines += [f"- Requirements covered by stories: {cov.get('requirements_with_stories_pct')}%",
              f"- Acceptance criteria with tests: {cov.get('acceptance_criteria_with_tests_pct')}%", ""]
    packages = store.contents(session, pid, A.RELEASE_PACKAGE)
    if packages:
        lines += ["## Release", "", f"- {packages[0]['key']} v{packages[0]['version']} at commit "
                  f"`{packages[0]['commit_sha'][:10]}`", "", "### Known limitations", ""]
        lines += [f"- {item}" for item in packages[0]["known_limitations"]] or ["- None recorded"]
        lines.append("")
    unfinished = ["BLOCKED", "TODO", "BACKLOG", "IN_PROGRESS", "IN_REVIEW"]
    open_tickets = list(session.scalars(select(Ticket).where(
        Ticket.project_id == pid, Ticket.type != "epic", Ticket.status.in_(unfinished)).order_by(Ticket.number)))
    lines += ["## Open items", ""]
    lines += [f"- {t.key} [{t.status.replace('_', ' ').title()}] {t.title}" for t in open_tickets[:40]] or ["- None"]
    lines += ["", "## How to run it", "",
              "Download the source from the project page; the bundle contains `START-HERE.md` and one-click launchers "
              "(`run.bat`, `run.command`, `run.sh`).", ""]
    return "\n".join(lines)
