"""Delivery stages: development, QA, documentation, release packaging and preview.

Generated applications use the approved ``fullstack-fastapi-react`` layout:
``backend/`` (FastAPI) and ``frontend/`` (React + TypeScript + Vite). All code
changes happen on the branch ``coworker/increment-<n>`` of the project's
system-of-record repository; nothing reaches ``main`` until the CODE_MERGE
gate is approved (by an engineer, or automatically in autonomous mode when
every quality gate passed).
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

from sqlalchemy import select

from coworker_contracts.artefacts import (
    Defect,
    GateResult,
    ReleasePackage,
    Runbook,
    SourceChange,
    TestCase,
    TestExecution,
    TestResult,
)
from coworker_contracts.capabilities import FileChange
from coworker_contracts.enums import ActorType, ApprovalGate, ApprovalStatus, ArtefactType, ProjectState
from coworker_contracts.tools import SandboxStep
from coworker_core.db import Approval, Job, QualityGateResult, Ticket, User
from coworker_core.settings import REPO_ROOT
from coworker_execution import (
    Finding,
    UnsafeChangeError,
    apply_changes,
    apply_scaffold,
    dependency_check,
    frontend_dependency_check,
    load_allowlist,
    parse_bandit,
    parse_junit,
    parse_ruff,
    secret_scan,
)
from coworker_execution.preview import PreviewError
from coworker_git import GitRepository

from .. import artefact_store as store
from .. import memory, tickets
from ..approval_matrix import GATES
from ..autonomy import is_autonomous, settle_gate
from ..context import StageContext
from ..rendering import openapi_operations, render
from ..state_machine import transition
from .common import (
    StageBlocked,
    branch_name,
    current_increment_tasks,
    file_contents,
    file_tree,
    increment_scope,
    input_ref,
    load_architecture,
    load_plan,
    load_requirements,
    mark_validated,
    prepare_workspace,
    refs_for,
    request_approval,
)
from .teamwork import (
    begin_phase,
    finish_phase,
    raise_bug,
    run_specialist_reviews,
    team_guidance,
    update_bug,
)
from .verification import run_verification
from .workbench import Workbench

A = ArtefactType
ENGINEERING_PATHS = ("backend/app/", "backend/tests/", "frontend/src/", "frontend/index.html", "README.md", "docs/")
ACCEPTANCE_TESTS = "backend/tests/acceptance/"
QA_PATHS = (ACCEPTANCE_TESTS,)
DOC_PATHS = ("README.md", "docs/")
SANDBOX_DIR = REPO_ROOT / "infra" / "toolchain"
DEPENDENCY_LOCK = SANDBOX_DIR / "requirements.lock"
APPROVED_PACKAGE_JSON = SANDBOX_DIR / "frontend" / "package.json"
CODING_STANDARDS = REPO_ROOT / "templates" / "engineering" / "coding-standards.md"


# --------------------------------------------------------------------------- helpers


def _transition(ctx: StageContext, target: ProjectState, reason: str | None = None) -> None:
    if ctx.project.state != target.value:
        transition(ctx.session, ctx.project, target, actor_type=ActorType.SYSTEM, actor_id=ctx.actor, reason=reason)


def _architecture_brief(ctx: StageContext) -> str:
    architecture = load_architecture(ctx)
    return json.dumps({
        "data_model": architecture.data_model.model_dump(mode="json"),
        "api_specification": architecture.api_specification.model_dump(mode="json"),
        "workflow": architecture.workflow.model_dump(mode="json"),
        "components": [c.model_dump(mode="json") for c in architecture.components],
    }, indent=2)


def _record_source_change(ctx: StageContext, repo: GitRepository, sha: str, *, summary: str,
                          task_ref: str | None = None, defect_refs: list[str] | None = None,
                          execution_id: str | None = None) -> str:
    key = store.next_key(ctx.session, ctx.project.id, A.SOURCE_CHANGE, "SC")
    diff_key = f"projects/{ctx.project.id}/diffs/{key}-{sha[:12]}.patch"
    ctx.services.object_store.put(diff_key, repo.show_patch(sha).encode("utf-8"))
    files = repo.show_numstat(sha)
    change = SourceChange(
        key=key, task_ref=task_ref, defect_refs=defect_refs or [], summary=summary[:2000],
        branch=branch_name(ctx), commit_sha=sha,
        files=[{"path": e.path, "change_type": e.change_type, "additions": e.additions, "deletions": e.deletions}
               for e in files],
        diff_storage_key=diff_key,
    )
    store.upsert_artefact(
        ctx.session, project_id=ctx.project.id, type_=A.SOURCE_CHANGE, content=change.model_dump(mode="json"),
        created_by_type=ActorType.AGENT, created_by="engineering", owner="engineering",
        agent_execution_id=execution_id, change_note=f"commit {sha[:12]}",
    )
    ctx.emit("commit", f"{key} committed {sha[:10]}: {len(files)} file(s) - {summary.splitlines()[0][:120]}",
             key=key, sha=sha, files=[e.path for e in files][:60])
    return key


def _commit(ctx: StageContext, repo: GitRepository, message: str) -> str | None:
    return ctx.timed_tool("git.commit", {"message": message.splitlines()[0][:200]}, lambda: repo.commit_all(message))


def _apply_and_commit(ctx: StageContext, repo: GitRepository, changes: list[FileChange],
                      allowed: tuple[str, ...], message: str) -> str | None:
    try:
        applied = apply_changes(repo.workdir, changes, allowed)
    except UnsafeChangeError as exc:
        ctx.record_tool("workspace.apply_changes", {"files": [c.path for c in changes]}, ok=False,
                        duration_ms=0, summary=f"rejected: {exc}")
        raise StageBlocked(f"proposed change rejected by policy: {exc}") from exc
    ctx.record_tool("workspace.apply_changes", {"files": [a.path for a in applied]}, ok=True, duration_ms=0,
                    summary=f"{len(applied)} file(s)")
    for item in applied:
        ctx.emit("file", f"wrote {item.path}", path=item.path)
    return _commit(ctx, repo, message)


def _push(ctx: StageContext, repo: GitRepository, branch: str) -> None:
    ctx.timed_tool("git.push", {"branch": branch}, lambda: repo.push(branch))


def _criteria_text(criteria) -> str:
    return "\n".join(f"- {a.key} ({a.story_ref}): {a.statement}" for a in criteria) or "(none)"


def _stories_text(stories) -> str:
    return "\n".join(f"- {s.key} {s.title}: As a {s.as_a}, I want {s.i_want} so that {s.so_that}"
                     for s in stories) or "(none)"


def _build(ctx: StageContext, repo: GitRepository) -> tuple[bool, str]:
    result = ctx.run_sandbox(SandboxStep.BUILD, repo.workdir)
    log = f"exit code {result.exit_code}\nstdout:\n{result.stdout[-6000:]}\nstderr:\n{result.stderr[-6000:]}"
    return result.ok, log


def _thought(ctx: StageContext, prefix: str):
    def emit(text: str) -> None:
        ctx.emit("thought", f"{prefix}: {text[:600]}")
    return emit


def _lead_engineer(ctx: StageContext):
    eng = [a for a in ctx.team() if a.capability == "engineering"]
    return eng[0] if eng else None


def _recall(ctx: StageContext, query: str) -> list:
    """Lessons from earlier fixes that look relevant to ``query`` (the team's memory)."""
    lessons = memory.recall(ctx.session, capability="engineering", query=query)
    if lessons:
        ctx.emit("memory", f"Recalled {len(lessons)} lesson(s) from earlier builds", lessons=[x.id for x in lessons])
    return lessons


def _learn(ctx: StageContext, symptom: str, fix: str, failed_attempts: list[str], recalled: list) -> None:
    """A fix worked: remember it, and credit the lessons that were recalled for it."""
    if not symptom.strip() or not fix.strip():
        return
    memory.learn(ctx.session, capability="engineering", project_key=ctx.project.key, symptom=symptom, fix=fix,
                 failed_attempts=failed_attempts)
    memory.mark_helped(recalled)
    ctx.emit("memory", "Lesson learned: " + symptom[:140])


def _run_fix(ctx: StageContext, repo: GitRepository, *, problem_kind: str, evidence: str, criteria,
             standards: str, input_refs: list[dict[str, Any]], agent=None, lessons: list | None = None):
    evidence = "\n\n".join(part for part in (evidence, memory.as_prompt(lessons or [])) if part)
    bench = Workbench(ctx, repo, allowed=ENGINEERING_PATHS, protected=(ACCEPTANCE_TESTS,))
    engineer = agent or _lead_engineer(ctx)
    ctx.emit("stage", f"{engineer.name if engineer else 'Engineering'} is fixing: {problem_kind}")
    fixer = ctx.engineering
    if engineer is not None:
        fixer.persona = tickets.persona_text(engineer)
    result = fixer.fix(
        variables={"problem_kind": problem_kind, "evidence": evidence[:20000],
                   "acceptance_criteria": _criteria_text(criteria), "coding_standards": standards,
                   "allowed_paths": list(ENGINEERING_PATHS)},
        tools=bench.tools(), input_refs=input_refs, max_turns=ctx.services.settings.agent_max_turns,
        on_thought=_thought(ctx, "engineering"),
    )
    if not result.finished:
        ctx.emit("warning", f"Fix loop ended without finish after {result.turns} turns")
    return result


# --------------------------------------------------------------------------- development


def run_development(ctx: StageContext) -> None:
    settings = ctx.services.settings
    feedback = ctx.job.payload.get("feedback")
    branch = branch_name(ctx)
    tasks, stories, criteria = increment_scope(ctx)
    architecture = _architecture_brief(ctx)
    standards = CODING_STANDARDS.read_text(encoding="utf-8")
    repo = prepare_workspace(ctx, branch=branch, create_from_main=not feedback)
    begin_phase(ctx, "build")
    guidance = team_guidance(ctx)

    if feedback:
        result = _run_fix(ctx, repo, problem_kind="reviewer feedback", evidence=feedback, criteria=criteria,
                          standards=standards, input_refs=[{"kind": "feedback", "gate": ctx.job.payload.get("gate")}])
        sha = _commit(ctx, repo, f"Address review feedback\n\n{result.summary}")
        if sha:
            _record_source_change(ctx, repo, sha, summary=result.summary or "review feedback",
                                  execution_id=result.execution_id)
    else:
        ctx.emit("stage", f"Building {len(tasks)} task(s)", tasks=[f"{t.key} {t.title}" for t in tasks])
        for index, task in enumerate(tasks, start=1):
            ctx.checkpoint()
            task_artefact = store.get_artefact(ctx.session, ctx.project.id, A.ENGINEERING_TASK, task.key)
            ticket = tickets.ticket_for_task(ctx.session, ctx.project.id, task.key)
            engineer = ticket.assignee if ticket is not None else None
            ctx.emit("task", f"[{index}/{len(tasks)}] {task.key}: {task.title}"
                     + (f" - {engineer.name} ({ticket.key})" if engineer and ticket else ""), task=task.key)
            if ticket is not None:
                tickets.set_status(ctx.session, ticket, "IN_PROGRESS", actor=engineer)
                plan_text = ticket.approach or "Reading the existing code first."
                tickets.comment(ctx.session, ticket, f"Picking this up. {plan_text}", author=engineer)
            if task.kind == "scaffold":
                assert task.scaffold_template
                written = ctx.timed_tool(
                    "template.scaffold", {"template": task.scaffold_template},
                    lambda t=task: apply_scaffold(t.scaffold_template, repo.workdir, ctx.project.name),
                )
                ctx.emit("file", f"scaffolded {len(written)} files from {task.scaffold_template}",
                         files=written[:80])
                sha = repo.commit_all(f"{task.key}: {task.title}\n\nScaffolded from approved template "
                                      f"{task.scaffold_template} ({len(written)} files).")
                if sha:
                    sc_key = _record_source_change(ctx, repo, sha, summary=f"Scaffold from {task.scaffold_template}",
                                                   task_ref=task.key)
                    _track_commit(ctx, ticket, sc_key, sha, f"Scaffolded from {task.scaffold_template} ({len(written)} files)")
                continue
            task_criteria = [a for a in criteria if a.key in task.acceptance_criterion_refs] or [
                a for a in criteria if a.story_ref in task.story_refs]
            bench = Workbench(ctx, repo, allowed=ENGINEERING_PATHS, protected=(ACCEPTANCE_TESTS,))
            builder = ctx.engineering
            if engineer is not None:
                builder.persona = tickets.persona_text(engineer)
            task_lessons = _recall(ctx, f"{task.title} {task.description}")
            result = builder.implement_task(
                variables={
                    "task": task, "task_json": task.model_dump_json(indent=2),
                    "acceptance_criteria": _criteria_text(task_criteria),
                    "stories": _stories_text([s for s in stories if s.key in task.story_refs]),
                    "architecture": architecture, "coding_standards": standards,
                    "allowed_paths": list(ENGINEERING_PATHS),
                    "guidance": "\n\n".join(p for p in (guidance, memory.as_prompt(task_lessons)) if p),
                },
                tools=bench.tools(),
                input_refs=[input_ref(A.ENGINEERING_TASK, task.key,
                                      task_artefact.current_version if task_artefact else 1)],
                max_turns=settings.agent_max_turns, on_thought=_thought(ctx, task.key),
            )
            if not result.finished:
                ctx.emit("warning", f"{task.key}: turn budget used before finish; continuing with what was written")
            sha = _commit(ctx, repo, f"{task.key}: {task.title}\n\n{result.summary}")
            if sha is None:
                ctx.record_gate("TASK_" + task.key, [Finding("NO_CHANGES", "warning",
                                                              f"{task.key} produced no file changes")])
                continue
            sc_key = _record_source_change(ctx, repo, sha, summary=result.summary or task.title, task_ref=task.key,
                                           execution_id=result.execution_id)
            _track_commit(ctx, ticket, sc_key, sha, result.summary or task.title)
    _push(ctx, repo, branch)

    ctx.emit("stage", "Verifying the build (backend import, frontend typecheck and production build)")
    ok, log = _build(ctx, repo)
    iteration = 0
    tried: list[str] = []
    while not ok and iteration < settings.build_max_fix_iterations:
        ctx.checkpoint()
        iteration += 1
        recalled = _recall(ctx, log)
        failed_log = log
        result = _run_fix(ctx, repo, problem_kind=f"build failure (attempt {iteration})",
                          evidence=log + ("\n\nEarlier attempts that did not fix it:\n" + "\n".join(tried) if tried else ""),
                          criteria=criteria, standards=standards, lessons=recalled,
                          input_refs=[{"kind": "build_log", "iteration": iteration}])
        tried.append(f"attempt {iteration}: {result.summary or 'no summary'}")
        sha = _commit(ctx, repo, f"Fix build failure (attempt {iteration})\n\n{result.summary}")
        if sha:
            _record_source_change(ctx, repo, sha, summary=result.summary or "build fix",
                                  execution_id=result.execution_id)
            _push(ctx, repo, branch)
        ok, log = _build(ctx, repo)
        if ok:
            _learn(ctx, failed_log[-500:], result.summary, tried[:-1], recalled)

    ctx.record_gate("BUILD", [] if ok else [Finding("BUILD_FAILED", "blocking", log[-1500:])])
    if not ok:
        raise StageBlocked(f"build still failing after {iteration} fix attempt(s)")
    _transition(ctx, ProjectState.DEVELOPMENT)
    _transition(ctx, ProjectState.QA)
    run_specialist_reviews(ctx, "build", file_contents(repo, ("backend/app/", "frontend/src/")))
    finish_phase(ctx, "build", f"The build passes in the sandbox on {branch}; {len(tasks)} task(s) are in review.")
    ctx.job.result = {"branch": branch, "head": repo.head_sha(), "build_fix_iterations": iteration}


def _track_commit(ctx: StageContext, ticket, change_key: str, sha: str, summary: str) -> None:
    """Link the commit to the task's ticket and hand it over for QA."""
    if ticket is None:
        return
    engineer = ticket.assignee
    tickets.link_commit(ctx.session, ticket, change_key=change_key, sha=sha, summary=summary, actor=engineer)
    qa = ctx.lead("testing")
    tickets.comment(ctx.session, ticket, f"Implemented in {change_key} ({sha[:10]}): {summary[:400]}"
                    + (f" Handing over to {qa.name} for testing." if qa else ""), author=engineer, kind="handoff")
    tickets.set_status(ctx.session, ticket, "IN_REVIEW", actor=engineer)


# --------------------------------------------------------------------------- QA


def _next_case_key(existing: set[str]) -> str:
    numbers = [int(k.split("-")[1]) for k in existing if k.startswith("TC-") and k.split("-")[1].isdigit()]
    return f"TC-{(max(numbers) + 1) if numbers else 1:03d}"


def _remap_case_keys(cases, existing: set[str]) -> None:
    """New test cases must not overwrite earlier ones: give colliding keys fresh numbers."""
    taken = set(existing)
    for case in cases:
        if case.key in taken:
            case.key = _next_case_key(taken)
        taken.add(case.key)


def _generate_acceptance_tests(ctx: StageContext, repo: GitRepository, stories, criteria, feedback: str | None,
                               change_mode: bool = False):
    ctx.emit("info", "QA is writing acceptance tests" + (" for the change" if change_mode else "")
             + (" (revised)" if feedback else ""))
    existing_keys = {c["key"] for c in store.contents(ctx.session, ctx.project.id, A.TEST_CASE)}
    result = ctx.qa.generate(
        variables={"acceptance_criteria": _criteria_text(criteria), "stories": _stories_text(stories),
                   "architecture": _architecture_brief(ctx), "file_tree": file_tree(repo),
                   "file_contents": file_contents(repo, ("backend/app/", "backend/tests/acceptance/conftest.py")),
                   "feedback": feedback, "change_mode": change_mode, "increment": ctx.project.increment,
                   "next_case_key": _next_case_key(existing_keys)},
        input_refs=refs_for(ctx, [A.ACCEPTANCE_CRITERION, A.API_SPECIFICATION, A.WORKFLOW_SPECIFICATION]),
    )
    output = result.output
    if change_mode:
        _remap_case_keys(output.test_cases, existing_keys)
    acceptance_dir = repo.workdir / ACCEPTANCE_TESTS
    if acceptance_dir.is_dir() and not change_mode:  # first build: replace any previous suite entirely
        for old in acceptance_dir.rglob("*.py"):
            if old.name != "__init__.py":
                old.unlink()
    try:
        apply_changes(repo.workdir, output.files, QA_PATHS)
    except UnsafeChangeError as exc:
        raise StageBlocked(f"QA test files rejected by policy: {exc}") from exc
    for item in output.files:
        ctx.emit("file", f"wrote {item.path}", path=item.path)
    return result, output


def _store_tests(ctx: StageContext, repo: GitRepository, branch: str, result, qa_output, criteria, change_mode: bool):
    """Commit and record QA's tests (plan, cases, source change). Returns (coverage findings, case index)."""
    file_text = {c.path: c.content or "" for c in qa_output.files}
    coverage = _coverage_findings(criteria, qa_output.test_cases, file_text)
    sha = _commit(ctx, repo, f"QA: acceptance tests\n\n{len(qa_output.test_cases)} test cases covering "
                             f"{len(criteria)} acceptance criteria.")
    outputs = []
    if sha:
        key = _record_source_change(ctx, repo, sha, summary=f"Acceptance tests ({len(qa_output.test_cases)} cases)",
                                    execution_id=result.execution_id)
        outputs.append({"kind": "artefact", "type": A.SOURCE_CHANGE, "key": key})
    for type_, items in ((A.TEST_PLAN, [qa_output.test_plan]), (A.TEST_CASE, qa_output.test_cases)):
        for item in items:
            artefact, _ = store.upsert_artefact(
                ctx.session, project_id=ctx.project.id, type_=type_, content=item.model_dump(mode="json"),
                created_by_type=ActorType.AGENT, created_by="qa", owner="qa", agent_execution_id=result.execution_id,
            )
            outputs.append(input_ref(type_, artefact.key, artefact.current_version))
        if not change_mode:
            store.supersede_missing(ctx.session, ctx.project.id, type_, [i.key for i in items], ctx.actor)
    ctx.set_execution_outputs(result.execution_id, outputs)
    _push(ctx, repo, branch)
    ctx.commit()
    # Every current test case (earlier increments included) must pass: this is the regression suite.
    all_cases = [TestCase.model_validate(c) for c in store.contents(ctx.session, ctx.project.id, A.TEST_CASE)]
    return coverage, {(tc.test_file, tc.test_function): tc for tc in all_cases}


def run_qa(ctx: StageContext) -> None:
    settings = ctx.services.settings
    branch = branch_name(ctx)
    _tasks, stories, criteria = increment_scope(ctx)
    repo = prepare_workspace(ctx, branch=branch)
    standards = CODING_STANDARDS.read_text(encoding="utf-8")
    change_mode = ctx.project.increment > 1
    begin_phase(ctx, "testing")
    ctx.emit("stage", f"Quality assurance: {len(criteria)} acceptance criteria in scope"
             + (" (change: the existing regression suite is kept and re-run)" if change_mode else ""))

    result, qa_output = _generate_acceptance_tests(ctx, repo, stories, criteria, None, change_mode)
    # Smoke-run the new suite once; tests that cannot even run are the QA
    # capability's own defect, so it gets one chance to repair them.
    probe = ctx.run_sandbox(SandboxStep.TEST, repo.workdir)
    probe_cases = _junit_cases(repo)
    if not probe_cases or all(c.outcome == "error" for c in probe_cases):
        ctx.emit("warning", "Acceptance tests could not run; asking QA to repair them")
        result, qa_output = _generate_acceptance_tests(
            ctx, repo, stories, criteria,
            f"pytest output:\n{(probe.stdout + chr(10) + probe.stderr)[-8000:]}", change_mode)

    coverage, case_index = _store_tests(ctx, repo, branch, result, qa_output, criteria, change_mode)
    allowlist = load_allowlist(DEPENDENCY_LOCK)
    open_defects: dict[str, str] = {}
    stories_text = _stories_text(stories) + "\n\nAcceptance criteria:\n" + _criteria_text(criteria)
    rounds, stalled, previous_signature, previous_failing, tests_repaired = 0, 0, None, None, False
    attempts: list[str] = []  # what each earlier rework round changed, so the engineer does not repeat it
    e2e = None
    last_round: dict | None = None  # the previous fix: which problems it addressed and what it changed
    while True:  # rework loop: test, verify, fix, repeat - until everything passes or no progress is possible
        ctx.checkpoint()
        rounds += 1
        ctx.emit("stage", f"Quality gates and end-to-end check (round {rounds})")
        execution, findings, failing = _execute_quality_checks(ctx, repo, case_index, coverage, allowlist, rounds)
        _update_defects(ctx, execution, failing, open_defects)
        blocking = [f for f in findings if f.severity == "blocking"]
        e2e = None
        if not blocking:  # only start the application once the tests pass
            e2e = _end_to_end_check(ctx, repo, stories_text, feedback="\n".join(attempts) or None)
            blocking = [f for f in (e2e[0] if e2e else []) if f.severity == "blocking"]
        problems = {**{nodeid: f"FAILED {nodeid}: {message[:200]}" for nodeid, message in failing.items()},
                    **{f"{f.code}:{f.message[:80]}": f"{f.code}: {f.message[:200]}" for f in blocking}}
        signature = frozenset(problems)
        if last_round:  # what the previous fix removed is a verified lesson
            solved = last_round["signature"] - signature
            if solved:
                _learn(ctx, "; ".join(last_round["problems"][k] for k in sorted(solved)), last_round["fix"],
                       attempts[:-1], last_round["recalled"])
        if not blocking:
            break
        if rounds > settings.max_rework_rounds:
            ctx.emit("warning", f"Rework budget used up after {rounds - 1} round(s)")
            break
        stalled = stalled + 1 if signature == previous_signature else 0
        previous_signature = signature
        if stalled >= settings.rework_stall_limit:
            ctx.emit("warning", f"The same problems remained after {stalled} rework rounds; stopping instead of "
                                "repeating the same fixes")
            break
        evidence = "\n".join(
            [f"FAILED {nodeid}: {message}" for nodeid, message in failing.items()]
            + [f"{f.code}: {f.message}" for f in blocking if f.code != "TEST_FAILURES"])
        failing_now = frozenset(failing)
        if failing and failing_now == previous_failing and not tests_repaired:
            # The engineer already changed the code and the same tests still fail: the tests themselves may be wrong
            # (fixtures, test data, assertions). Engineers may not edit acceptance tests, so QA gets one repair pass.
            tests_repaired = True
            ctx.emit("warning", "The same tests still fail after a code fix; asking QA to check the tests themselves")
            result, qa_output = _generate_acceptance_tests(
                ctx, repo, stories, criteria,
                "These acceptance tests still fail after the application code was changed to fix them. Decide whether "
                "the TESTS are wrong (setup, fixtures, test data, wrong assertions or endpoints) and rewrite them so they "
                "verify the acceptance criteria correctly against the application as it is documented.\n" + evidence,
                change_mode)
            coverage, case_index = _store_tests(ctx, repo, branch, result, qa_output, criteria, change_mode)
            previous_failing = failing_now
            last_round = None  # the tests changed, so the next result says nothing about the last code fix
            continue
        previous_failing = failing_now
        recalled = _recall(ctx, evidence)
        if attempts:
            evidence += ("\n\nEarlier rework rounds that did NOT resolve this - do not repeat them:\n"
                         + "\n".join(attempts))
        if stalled:
            evidence += "\n\nThe same problems persisted. Re-read the failing code path and try a different approach."
        owner = _owner_of_open_bugs(ctx, open_defects)
        tests_failed = any(f.severity == "blocking" for f in findings)
        kind = "failing acceptance tests and quality findings" if tests_failed else "failed end-to-end verification"
        fix = _run_fix(ctx, repo, problem_kind=kind, evidence=evidence, criteria=criteria, standards=standards,
                       agent=owner, lessons=recalled,
                       input_refs=[{"kind": "artefact", "type": A.TEST_EXECUTION, "key": execution}])
        attempts.append(f"round {rounds}: {fix.summary or 'no summary'}")
        last_round = {"signature": signature, "problems": problems, "fix": fix.summary or "", "recalled": recalled}
        defect_keys = sorted(set(open_defects.values()))
        fix_sha = _commit(ctx, repo, f"Rework round {rounds}: fix {', '.join(defect_keys) or 'verification findings'}"
                                     f"\n\n{fix.summary}")
        if fix_sha:
            sc_key = _record_source_change(ctx, repo, fix_sha, summary=fix.summary or "rework",
                                           defect_refs=defect_keys, execution_id=fix.execution_id)
            _mark_defects_fixed(ctx, open_defects, sc_key, fix_sha)
            _push(ctx, repo, branch)
        ctx.commit()

    store.rebuild_trace_links(ctx.session, ctx.project.id)
    gate = ctx.record_gate("QA_GATES", findings)
    if not gate.passed:
        for key in set(open_defects.values()):
            _set_defect_status(ctx, key, "unresolved")
        raise StageBlocked(f"quality gates failing after {rounds - 1} rework round(s); "
                           f"{len(set(open_defects.values()))} unresolved defect(s)")
    _finish_end_to_end(ctx, e2e)
    _verify_stale_defects(ctx, execution)
    mark_validated(ctx, [A.TEST_PLAN, A.TEST_CASE, A.TEST_EXECUTION, A.SOURCE_CHANGE, A.DEFECT])
    reworked = f" after {rounds - 1} rework round(s)" if rounds > 1 else ""
    ctx.emit("success", f"All quality gates passed ({execution}){reworked}")
    _close_task_tickets(ctx, execution)
    finish_phase(ctx, "testing", f"All quality gates passed in {execution}; no open defects.")
    ctx.job.result = {"iterations": rounds, "test_execution": execution}


def _end_to_end_check(ctx: StageContext, repo: GitRepository, stories_text: str, feedback: str | None):
    """Start the application and have the verifier use it end to end. None when there is no runtime to start."""
    findings, checks, verdict = run_verification(ctx, repo, stories_text=stories_text, feedback=feedback)
    if not checks and not findings:  # no runtime available (for example in unit tests)
        return None
    if any(f.severity == "blocking" for f in findings):
        ctx.emit("warning", "End-to-end verification found problems; they go back to an engineer")
    return findings, checks, verdict


def _finish_end_to_end(ctx: StageContext, result) -> None:
    """Record the end-to-end gate of the final round and block the stage if it failed."""
    if result is None:
        return
    findings, checks, verdict = result
    passed = [c for c in checks if c["passed"]]
    findings = [*findings, *[Finding("E2E_PASSED", "info", f"{c['journey']}: {c['evidence']}") for c in passed]]
    gate = ctx.record_gate("E2E_VERIFICATION", findings)
    qa = ctx.lead("testing")
    ticket_note = f"End-to-end verification: {len(passed)} of {len(checks)} checks passed. {verdict}".strip()
    for ticket in ctx.session.scalars(select(Ticket).where(
            Ticket.project_id == ctx.project.id, Ticket.increment == ctx.project.increment,
            Ticket.type == "task", Ticket.status == "IN_REVIEW").limit(1)):
        tickets.comment(ctx.session, ticket, ticket_note, author=qa, kind="handoff")
    if not gate.passed:
        raise StageBlocked("end-to-end verification failed: " + "; ".join(
            f.message for f in findings if f.severity == "blocking")[:600])
    ctx.emit("success", f"End-to-end verification passed ({len(passed)} checks)")


def _verify_stale_defects(ctx: StageContext, execution_key: str) -> None:
    """All quality gates passed, so defects left open by an earlier (blocked or retried) run are resolved.

    Without this, defects recorded by a failed run stayed 'unresolved' forever and blocked release readiness
    even though the retry passed every test."""
    stale = [d for d in store.contents(ctx.session, ctx.project.id, A.DEFECT)
             if d["status"] in ("open", "unresolved", "fixed")]
    for defect in stale:
        _set_defect_status(ctx, defect["key"], "verified", execution=execution_key)
    if stale:
        ctx.emit("ticket", f"{len(stale)} earlier defect(s) verified as resolved by {execution_key}",
                 defects=[d["key"] for d in stale])


def _owner_of_open_bugs(ctx: StageContext, open_defects: dict[str, str]):
    for defect_key in open_defects.values():
        ticket = tickets.ticket_for_task(ctx.session, ctx.project.id, defect_key)
        if ticket is not None and ticket.assignee is not None:
            return ticket.assignee
    return None


def _close_task_tickets(ctx: StageContext, execution_key: str) -> None:
    """QA verified the build: the increment's task tickets move from review to done."""
    content = store.content_of(ctx.session, ctx.project.id, A.TEST_EXECUTION, execution_key) or {}
    summary = f"{content.get('passed', 0)} acceptance test(s) pass in {execution_key}."
    qa = ctx.lead("testing")
    verified = []
    for ticket in ctx.session.scalars(select(Ticket).where(
            Ticket.project_id == ctx.project.id, Ticket.increment == ctx.project.increment, Ticket.type == "task",
            Ticket.task_key.like("TASK-%"), Ticket.status == "IN_REVIEW")):
        tickets.comment(ctx.session, ticket, f"Verified by QA: {summary}", author=qa, kind="handoff")
        tickets.set_status(ctx.session, ticket, "DONE", actor=qa)
        verified.append(ticket.key)
    if verified:
        ctx.emit("ticket", f"QA verified {len(verified)} task ticket(s)", tickets=verified)


def _junit_cases(repo: GitRepository):
    path = repo.workdir / ".coworker" / "junit.xml"
    if not path.is_file():
        return []
    try:
        return parse_junit(path.read_text(encoding="utf-8"))
    except Exception:  # malformed report
        return []


def _coverage_findings(criteria, test_cases, file_text: dict[str, str]) -> list[Finding]:
    findings = []
    covered = {ref for tc in test_cases for ref in tc.acceptance_criterion_refs}
    for criterion in criteria:
        if criterion.key not in covered:
            findings.append(Finding("AC_NOT_TESTED", "blocking", f"{criterion.key} has no test case",
                                    [criterion.key]))
    scope = {a.key for a in criteria}
    for tc in test_cases:
        for ref in tc.acceptance_criterion_refs:
            if ref not in scope:
                findings.append(Finding("TEST_REF_OUT_OF_SCOPE", "warning",
                                        f"{tc.key} references {ref}, which is not in scope", [tc.key]))
        source = file_text.get(f"backend/{tc.test_file}", "")
        if f"def {tc.test_function}(" not in source:
            findings.append(Finding("TEST_NOT_IMPLEMENTED", "blocking",
                                    f"{tc.key} names {tc.test_file}::{tc.test_function}, which does not exist",
                                    [tc.key]))
    return findings


def _execute_quality_checks(ctx: StageContext, repo: GitRepository, case_index, coverage: list[Finding],
                            allowlist: dict[str, str], iteration: int):
    workdir: Path = repo.workdir
    junit_path = workdir / ".coworker" / "junit.xml"
    if junit_path.exists():
        junit_path.unlink()
    build_run = ctx.run_sandbox(SandboxStep.BUILD, workdir)
    test_run = ctx.run_sandbox(SandboxStep.TEST, workdir)
    lint_run = ctx.run_sandbox(SandboxStep.LINT, workdir)
    sast_run = ctx.run_sandbox(SandboxStep.SAST, workdir)

    cases = _junit_cases(repo)
    results, failing = [], {}
    passed_cases: set[str] = set()
    for case in cases:
        tc = case_index.get((case.file, case.function))
        results.append(TestResult(test_case_ref=tc.key if tc else None, nodeid=case.nodeid, outcome=case.outcome,
                                  duration_seconds=case.duration_seconds, message=case.message))
        if case.outcome in {"failed", "error"}:
            failing[case.nodeid] = (case.message or "")[:1500]
        elif case.outcome == "passed" and tc:
            passed_cases.add(tc.key)

    counts = {o: sum(1 for r in results if r.outcome == o) for o in ("passed", "failed", "error", "skipped")}
    ctx.emit("test", f"Tests: {counts['passed']} passed, {counts['failed']} failed, {counts['error']} errors",
             passed=counts["passed"], failed=counts["failed"], errors=counts["error"],
             failing=list(failing)[:20])
    test_findings: list[Finding] = []
    if not cases:
        test_findings.append(Finding("NO_TEST_RESULTS", "blocking",
                                     f"no JUnit results (pytest exit {test_run.exit_code}): "
                                     f"{(test_run.stdout + test_run.stderr)[-800:]}"))
    if failing:
        test_findings.append(Finding("TEST_FAILURES", "blocking", f"{len(failing)} test(s) failing", sorted(failing)))
    not_passing = sorted({tc.key for tc in case_index.values()} - passed_cases)
    if cases and not_passing:
        test_findings.append(Finding("TEST_CASE_NOT_PASSING", "blocking",
                                     f"test cases without a passing result: {', '.join(not_passing)}", not_passing))
    build_findings = [] if build_run.ok else [Finding("BUILD_FAILED", "blocking",
                                                      (build_run.stdout + build_run.stderr)[-1500:])]
    lint_findings = parse_ruff(lint_run.stdout)
    sast_findings = parse_bandit(sast_run.stdout)
    secret_findings = secret_scan(workdir)
    dependency_findings = (dependency_check(workdir / "backend", allowlist)
                           + frontend_dependency_check(workdir / "frontend" / "package.json", APPROVED_PACKAGE_JSON))
    ctx.record_tool("scan.secrets", {}, ok=not secret_findings, duration_ms=0,
                    summary=f"{len(secret_findings)} finding(s)")
    ctx.record_tool("scan.dependencies", {"lock": DEPENDENCY_LOCK.name}, ok=not dependency_findings,
                    duration_ms=0, summary=f"{len(dependency_findings)} finding(s)")

    groups = [
        ("BUILD", build_findings, "backend import and frontend production build"),
        ("TESTS", test_findings, f"{counts['passed']} passed, {counts['failed']} failed, {counts['error']} errors"),
        ("ACCEPTANCE_COVERAGE", coverage, "every in-scope acceptance criterion has an implemented test case"),
        ("STATIC_ANALYSIS", lint_findings, "ruff"),
        ("SECURITY_SAST", sast_findings, "bandit"),
        ("SECRET_SCAN", secret_findings, "secret patterns"),
        ("DEPENDENCIES", dependency_findings, "approved, pinned backend and frontend dependencies"),
    ]
    gates, all_findings = [], []
    for name, findings, description in groups:
        blocking = [f for f in findings if f.severity == "blocking"]
        gates.append(GateResult(gate=name, passed=not blocking, blocking=bool(blocking),
                                summary=f"{description}; {len(blocking)} blocking, "
                                        f"{len(findings) - len(blocking)} warning(s)"))
        all_findings.extend(findings)

    evidence = []
    if junit_path.is_file():
        evidence_key = f"projects/{ctx.project.id}/evidence/{ctx.job.id}/iteration-{iteration}/junit.xml"
        ctx.services.object_store.put(evidence_key, junit_path.read_bytes())
        evidence.append(evidence_key)
    for name, run in (("build", build_run), ("pytest", test_run), ("ruff", lint_run), ("bandit", sast_run)):
        key = f"projects/{ctx.project.id}/evidence/{ctx.job.id}/iteration-{iteration}/{name}.log"
        ctx.services.object_store.put(key, f"exit {run.exit_code}\n{run.stdout}\n{run.stderr}".encode())
        evidence.append(key)

    te_key = store.next_key(ctx.session, ctx.project.id, A.TEST_EXECUTION, "TE")
    execution = TestExecution(
        key=te_key, commit_sha=repo.head_sha(), iteration=iteration, passed=counts["passed"],
        failed=counts["failed"], errors=counts["error"], skipped=counts["skipped"], results=results,
        gates=gates, evidence_storage_keys=evidence,
    )
    store.upsert_artefact(ctx.session, project_id=ctx.project.id, type_=A.TEST_EXECUTION,
                          content=execution.model_dump(mode="json"), created_by_type=ActorType.SYSTEM,
                          created_by="orchestrator", owner="qa")
    return te_key, all_findings, failing


def _update_defects(ctx: StageContext, execution_key: str, failing: dict[str, str],
                    open_defects: dict[str, str]) -> None:
    for nodeid, defect_key in list(open_defects.items()):
        if nodeid not in failing:
            _set_defect_status(ctx, defect_key, "verified", execution=execution_key)
            del open_defects[nodeid]
    content = store.content_of(ctx.session, ctx.project.id, A.TEST_EXECUTION, execution_key) or {}
    tc_by_node = {r["nodeid"]: r["test_case_ref"] for r in content.get("results", [])}
    for nodeid, message in failing.items():
        if nodeid in open_defects:
            continue
        key = store.next_key(ctx.session, ctx.project.id, A.DEFECT, "DEF")
        defect = Defect(key=key, title=f"Failing test {nodeid}"[:200], description=message or "test failed",
                        severity="major", status="open", test_case_ref=tc_by_node.get(nodeid),
                        test_execution_ref=execution_key)
        store.upsert_artefact(ctx.session, project_id=ctx.project.id, type_=A.DEFECT,
                              content=defect.model_dump(mode="json"), created_by_type=ActorType.SYSTEM,
                              created_by="orchestrator", owner="qa")
        open_defects[nodeid] = key
        case_ref = tc_by_node.get(nodeid)
        case = store.content_of(ctx.session, ctx.project.id, A.TEST_CASE, case_ref) if case_ref else None
        raise_bug(ctx, defect_key=key, title=f"Failing test {nodeid.split('::')[-1]}", message=message or "test failed",
                  story_ref=(case or {}).get("story_refs", [None])[0], test_case=case_ref, execution=execution_key)


def _set_defect_status(ctx: StageContext, key: str, status: str, fix_ref: str | None = None,
                       sha: str | None = None, execution: str | None = None) -> None:
    content = store.content_of(ctx.session, ctx.project.id, A.DEFECT, key)
    if content is None or (content["status"] == status and not fix_ref):
        return
    update_bug(ctx, key, status, source_change=fix_ref, sha=sha, execution=execution)
    updated = {**content, "status": status}
    if fix_ref:
        updated["fix_source_change_ref"] = fix_ref
    store.upsert_artefact(ctx.session, project_id=ctx.project.id, type_=A.DEFECT, content=updated,
                          created_by_type=ActorType.SYSTEM, created_by="orchestrator", owner="qa",
                          change_note=f"status -> {status}")


def _mark_defects_fixed(ctx: StageContext, open_defects: dict[str, str], source_change_key: str,
                        sha: str | None = None) -> None:
    for key in set(open_defects.values()):
        _set_defect_status(ctx, key, "fixed", fix_ref=source_change_key, sha=sha)


# --------------------------------------------------------------------------- documentation


def _latest_execution(ctx: StageContext) -> dict[str, Any]:
    executions = store.contents(ctx.session, ctx.project.id, A.TEST_EXECUTION)
    if not executions:
        raise StageBlocked("no test execution evidence exists")
    return max(executions, key=lambda e: int(e["key"].split("-")[1]))


def run_documentation(ctx: StageContext) -> None:
    branch = branch_name(ctx)
    tasks, stories, criteria = increment_scope(ctx)
    if ctx.project.increment > 1:  # documentation always describes the whole application, not just the change
        requirements = load_requirements(ctx)
        stories, criteria = requirements.stories, requirements.acceptance_criteria
    repo = prepare_workspace(ctx, branch=branch)
    execution = _latest_execution(ctx)
    if execution["commit_sha"] != repo.head_sha():
        raise StageBlocked("branch head differs from the tested commit; QA must run again")
    begin_phase(ctx, "release")
    ctx.emit("stage", "Writing documentation (README, user guide, runbook, API reference, test evidence)")

    openapi_run = ctx.run_sandbox(SandboxStep.OPENAPI, repo.workdir)
    if not openapi_run.ok:
        raise StageBlocked(f"could not export the OpenAPI document: {openapi_run.stderr[-800:]}")
    openapi = json.loads(openapi_run.stdout)
    api_reference = render("documentation/api-reference.md.j2", operations=openapi_operations(openapi),
                           title=openapi.get("info", {}).get("title", ""),
                           version=openapi.get("info", {}).get("version", ""), commit_sha=execution["commit_sha"])

    plan = load_plan(ctx)
    in_scope = {t.key for t in tasks}
    deferred = [t for t in plan.tasks if t.key not in in_scope] if ctx.project.increment == 1 else []
    result = ctx.documentation.generate(
        variables={
            "stories": _stories_text(stories) + "\n\nAcceptance criteria:\n" + _criteria_text(criteria),
            "deferred": "\n".join(f"- {t.key} {t.title} ({t.milestone})" for t in deferred) or "(none)",
            "file_tree": file_tree(repo), "file_contents": file_contents(repo, ("backend/app/", "frontend/src/")),
            "packaging": file_contents(repo, ("backend/requirements",
                                              "frontend/package.json")),
        },
        input_refs=[input_ref(A.TEST_EXECUTION, execution["key"], 1)],
    )
    docs = result.output
    test_cases = {tc["key"]: tc for tc in store.contents(ctx.session, ctx.project.id, A.TEST_CASE)}
    rows = [{"key": r["test_case_ref"] or "-", "title": test_cases.get(r["test_case_ref"], {}).get("title", ""),
             "acs": test_cases.get(r["test_case_ref"], {}).get("acceptance_criterion_refs", []),
             "nodeid": r["nodeid"], "outcome": r["outcome"]} for r in execution["results"]]
    test_evidence = render("documentation/test-evidence.md.j2", execution=execution, rows=rows)
    verified = (
        "\n\n---\n\n## Verified facts\n\n"
        "_Appended by the EY Digital Co-worker from recorded evidence._\n\n"
        f"- Tested commit: `{execution['commit_sha']}`\n"
        f"- Test execution {execution['key']}: {execution['passed']} passed, {execution['failed']} failed, "
        f"{execution['errors']} errors\n"
        "- API reference generated from the application's OpenAPI document: [docs/api-reference.md]"
        "(docs/api-reference.md)\n- Test evidence: [docs/test-evidence.md](docs/test-evidence.md)\n"
    )
    changes = [
        FileChange(path="README.md", action="update", content=docs.readme_md.rstrip() + verified),
        FileChange(path="docs/user-guide.md", action="create", content=docs.user_guide_md),
        FileChange(path="docs/runbook.md", action="create", content=docs.runbook_md),
        FileChange(path="docs/api-reference.md", action="create", content=api_reference),
        FileChange(path="docs/test-evidence.md", action="create", content=test_evidence),
    ]
    sha = _apply_and_commit(ctx, repo, changes, DOC_PATHS, f"Documentation for increment {ctx.project.increment}")
    if sha:
        _record_source_change(ctx, repo, sha, summary="Generated documentation (README, user guide, runbook, "
                              "API reference, test evidence)", execution_id=result.execution_id)
        _push(ctx, repo, branch)
        non_doc = [e.path for e in repo.show_numstat(sha) if not e.path.startswith(DOC_PATHS)]
        if non_doc:
            raise StageBlocked(f"documentation commit changed non-documentation files: {non_doc}")
    ctx.record_gate("DOCUMENTATION", [] if docs.known_limitations else [
        Finding("NO_KNOWN_LIMITATIONS", "warning", "documentation lists no known limitations")])
    ctx.job.result = {"known_limitations": docs.known_limitations, "tested_commit": execution["commit_sha"],
                      "docs_commit": sha}
    approval = request_approval(ctx, ApprovalGate.CODE_MERGE,
                                f"Branch {branch}: {execution['passed']} tests passing in {execution['key']}; "
                                f"review the diff and evidence before merge to main.")
    settle_gate(ctx, approval)


# --------------------------------------------------------------------------- release packaging


def run_release_packaging(ctx: StageContext) -> None:
    session, project = ctx.session, ctx.project
    branch = branch_name(ctx)
    ctx.emit("stage", "Merging to main and packaging the release")
    repo = prepare_workspace(ctx, branch=None)
    merged_sha = ctx.timed_tool("git.merge", {"branch": branch, "into": "main"},
                                lambda: repo.merge_no_ff(branch, f"Merge {branch} (CODE_MERGE approved)"))
    _push(ctx, repo, "main")

    archive_path = repo.workdir.parent / f"{ctx.job.id}.tar.gz"
    ctx.timed_tool("git.archive", {"ref": merged_sha[:12]}, lambda: repo.archive(merged_sha, archive_path))
    existing = store.list_artefacts(session, project.id, [A.RELEASE_PACKAGE])
    release_key = existing[0].key if existing else "REL-001"
    archive_key = f"projects/{project.id}/releases/{release_key}-{merged_sha[:12]}.tar.gz"
    ctx.services.object_store.put(archive_key, archive_path.read_bytes())
    archive_path.unlink(missing_ok=True)

    execution = _latest_execution(ctx)
    plan = load_plan(ctx)
    tasks = current_increment_tasks(plan, project.planning_notes.get("active_milestone"))
    in_scope = {t.key for t in tasks}
    _, stories, _ = increment_scope(ctx)
    doc_job_result = _last_documentation_result(ctx)
    approvals = _approval_records(ctx)
    version = f"0.{project.increment}.0"
    tag = f"v{version}"
    ctx.timed_tool("git.tag", {"tag": tag, "ref": merged_sha[:12]}, lambda: repo.tag(tag, merged_sha,
                                                                                   f"Release {version} of {project.name}"))
    _push_tag(ctx, repo, tag)
    change = None
    if project.increment > 1:
        change_ticket = tickets.get_ticket(session, project.id, project.planning_notes.get("change_ticket", ""))
        if change_ticket is not None:
            change = {"key": change_ticket.key, "title": change_ticket.title, "description": change_ticket.description}
    notes = render("documentation/release-notes.md.j2", project_name=project.name, version=version,
                   release_key=release_key, commit_sha=merged_sha, execution=execution, tasks=tasks,
                   stories=stories,
                   deferred=[t for t in plan.tasks if t.key not in in_scope] if project.increment == 1 else [],
                   known_limitations=doc_job_result.get("known_limitations", []), approvals=approvals, change=change)
    package = ReleasePackage(
        key=release_key, version=version, commit_sha=merged_sha, archive_storage_key=archive_key,
        included_task_refs=sorted(in_scope), test_execution_ref=execution["key"],
        gates=[GateResult(**g) for g in execution["gates"]], approvals=approvals, release_notes_md=notes,
        known_limitations=doc_job_result.get("known_limitations", []),
    )
    store.upsert_artefact(session, project_id=project.id, type_=A.RELEASE_PACKAGE,
                          content=package.model_dump(mode="json"), created_by_type=ActorType.SYSTEM,
                          created_by="orchestrator", owner="documentation")
    runbook_path = repo.workdir / "docs" / "runbook.md"
    runbook = Runbook(key="RB-001", title=f"{project.name} runbook",
                      content_md=runbook_path.read_text(encoding="utf-8") if runbook_path.is_file() else "",
                      commit_sha=merged_sha)
    store.upsert_artefact(session, project_id=project.id, type_=A.RUNBOOK, content=runbook.model_dump(mode="json"),
                          created_by_type=ActorType.SYSTEM, created_by="orchestrator", owner="documentation")
    store.rebuild_trace_links(session, project.id)

    gate = ctx.record_gate("RELEASE_READINESS", _release_readiness(ctx, runbook))
    if gate.passed:
        mark_validated(ctx, [A.RELEASE_PACKAGE, A.RUNBOOK])
    _transition(ctx, ProjectState.RELEASE_REVIEW)
    approval = request_approval(ctx, ApprovalGate.RELEASE,
                                f"{release_key} v{version} at {merged_sha[:12]} - approve for a controlled demo "
                                f"deployment.")
    ctx.job.result = {"release": release_key, "commit": merged_sha, "tag": tag}
    if settle_gate(ctx, approval) and is_autonomous(ctx):
        closed = tickets.close_out_release(session, project, version=version, commit_sha=merged_sha,
                                           release_key=release_key)
        finish_phase(ctx, "release", f"Release {release_key} v{version} is packaged at {merged_sha[:10]} and approved.")
        ctx.emit("success", f"Release {release_key} v{version} approved; the application is built and tested "
                            f"({len(closed)} ticket(s) closed)")
        start_preview_in_job(ctx)


def _push_tag(ctx: StageContext, repo: GitRepository, tag: str) -> None:
    ctx.timed_tool("git.push_tag", {"tag": tag}, lambda: repo.push_tag(tag))


def _last_documentation_result(ctx: StageContext) -> dict[str, Any]:
    job = ctx.session.scalar(
        select(Job).where(Job.project_id == ctx.project.id, Job.job_type == "documentation",
                          Job.status == "SUCCEEDED").order_by(Job.finished_at.desc()).limit(1)
    )
    return job.result if job else {}


def _approval_records(ctx: StageContext) -> list[dict[str, Any]]:
    rows = ctx.session.execute(
        select(Approval, User.email).join(User, User.id == Approval.decided_by, isouter=True)
        .where(Approval.project_id == ctx.project.id, Approval.status == ApprovalStatus.APPROVED)
        .order_by(Approval.decided_at)
    ).all()
    return [{"gate": a.gate, "decided_by": email or a.decided_by or "system (autonomous)", "status": a.status,
             "decided_at": a.decided_at.isoformat() if a.decided_at else "", "reason": a.decision_reason}
            for a, email in rows]


def _release_readiness(ctx: StageContext, runbook: Runbook) -> list[Finding]:
    findings: list[Finding] = []
    latest_qa = ctx.session.scalar(
        select(QualityGateResult).where(QualityGateResult.project_id == ctx.project.id,
                                        QualityGateResult.gate == "QA_GATES")
        .order_by(QualityGateResult.created_at.desc()).limit(1))
    if latest_qa is None or not latest_qa.passed:
        findings.append(Finding("QA_GATES_NOT_PASSED", "blocking", "latest QA gate evaluation did not pass"))
    for defect in store.contents(ctx.session, ctx.project.id, A.DEFECT):
        if defect["status"] in {"open", "unresolved"}:
            findings.append(Finding("OPEN_DEFECT", "blocking", f"{defect['key']} is {defect['status']}",
                                    [defect["key"]]))
    latest_e2e = ctx.session.scalar(
        select(QualityGateResult).where(QualityGateResult.project_id == ctx.project.id,
                                        QualityGateResult.gate == "E2E_VERIFICATION")
        .order_by(QualityGateResult.created_at.desc()).limit(1))
    if latest_e2e is not None and not latest_e2e.passed:
        findings.append(Finding("E2E_NOT_PASSED", "blocking", "the latest end-to-end verification did not pass"))
    approved_gates = {a["gate"] for a in _approval_records(ctx)}
    for gate in GATES:
        if gate == ApprovalGate.RELEASE or (gate == ApprovalGate.CHANGE_IMPACT and ctx.project.increment == 1):
            continue
        if gate.value not in approved_gates:
            findings.append(Finding("APPROVAL_MISSING", "blocking", f"no recorded approval for {gate.value}"))
    if not runbook.content_md.strip():
        findings.append(Finding("RUNBOOK_MISSING", "blocking", "docs/runbook.md is missing from the release"))
    return findings


# --------------------------------------------------------------------------- preview


def prepare_preview_workspace(services, project, run_sandbox) -> Path:
    """Check out ``main`` into the project's preview directory and build the frontend."""
    origin = services.settings.repositories_dir / f"{project.key.lower()}.git"
    target = services.settings.previews_dir / project.key.lower()
    if target.exists():
        shutil.rmtree(target)
    repo = GitRepository.clone(origin, target)
    repo.checkout_remote_branch("main")
    result = run_sandbox(SandboxStep.FRONTEND_BUILD, target)
    if not result.ok:
        raise PreviewError(f"frontend build failed: {(result.stdout + result.stderr)[-800:]}")
    return target


def start_preview_in_job(ctx: StageContext) -> None:
    preview = ctx.services.preview
    if preview is None:
        return
    try:
        ctx.emit("stage", "Starting a live preview of the application")
        workspace = prepare_preview_workspace(ctx.services, ctx.project, ctx.run_sandbox)
        info = preview.start(ctx.project.key, workspace)
    except (PreviewError, OSError) as exc:
        ctx.emit("warning", f"Preview could not be started: {exc}")
        return
    ctx.job.result = {**(ctx.job.result or {}), "preview_url": info.url}
    ctx.emit("preview", f"Application running at {info.url}", url=info.url)
