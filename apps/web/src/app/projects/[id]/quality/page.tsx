"use client";

import { ResultBadge } from "@/components/Badges";
import { ArtefactTable, Empty, Findings, Section } from "@/components/Common";
import { useProject } from "@/components/ProjectContext";
import { api, formatDate } from "@/lib/api";
import { useData } from "@/lib/useData";
import type { ArtefactDetail, ArtefactSummary, GateResult } from "@/lib/types";

export default function QualityPage() {
  const { project, version } = useProject();
  const id = project?.id;
  const artefacts = useData(() => (id ? api.get<ArtefactSummary[]>(`/api/projects/${id}/artefacts?type=TestPlan&type=TestCase&type=Defect&type=ReleasePackage&type=Runbook`) : Promise.resolve([])), [id, version]);
  const executions = useData(async () => {
    if (!id) return [];
    const list = await api.get<ArtefactSummary[]>(`/api/projects/${id}/artefacts?type=TestExecution`);
    const details = await Promise.all(list.map((a) => api.get<ArtefactDetail>(`/api/projects/${id}/artefacts/${a.id}`)));
    return details.sort((a, b) => b.key.localeCompare(a.key));
  }, [id, version]);
  const gates = useData(() => (id ? api.get<GateResult[]>(`/api/projects/${id}/quality-gates`) : Promise.resolve([])), [id, version]);
  if (!project) return null;
  const byType = (t: string) => artefacts.data?.filter((a) => a.type === t) ?? [];
  const latestGate = (name: string) => gates.data?.find((g) => g.gate === name);

  return (
    <>
      <Section title="Quality gates">
        <p className="muted">Blocking findings prevent the merge and release approvals (README section 8, Phase 4).</p>
        <div className="coverage">
          {["DISCOVERY_VALIDATION", "REQUIREMENTS_VALIDATION", "ARCHITECTURE_VALIDATION", "PLAN_VALIDATION", "BUILD", "QA_GATES", "DOCUMENTATION", "RELEASE_READINESS"].map((g) => {
            const r = latestGate(g);
            return <div key={g} className="metric"><ResultBadge ok={r?.passed} /><div className="label">{g.replaceAll("_", " ")}</div></div>;
          })}
        </div>
        {latestGate("QA_GATES") && <Findings findings={latestGate("QA_GATES")!.findings} />}
      </Section>
      <Section title="Test executions (sandbox evidence)">
        {executions.data?.length ? executions.data.map((e) => (
          <div key={e.id} className="card inner">
            <div className="row"><strong>{e.key} - iteration {e.content.iteration} - commit <code>{e.content.commit_sha.slice(0, 10)}</code></strong>
              <span className="muted">{formatDate(e.updated_at)}</span></div>
            <p>{e.content.passed} passed, {e.content.failed} failed, {e.content.errors} errors, {e.content.skipped} skipped</p>
            <table className="dense">
              <thead><tr><th>Gate</th><th>Result</th><th>Summary</th></tr></thead>
              <tbody>{e.content.gates.map((g: { gate: string; passed: boolean; summary: string }) => (
                <tr key={g.gate}><td>{g.gate}</td><td><ResultBadge ok={g.passed} /></td><td>{g.summary}</td></tr>
              ))}</tbody>
            </table>
            <details><summary>Test results</summary>
              <table className="dense">
                <thead><tr><th>Test case</th><th>Test</th><th>Outcome</th><th>Message</th></tr></thead>
                <tbody>{e.content.results.map((r: { nodeid: string; test_case_ref: string | null; outcome: string; message: string | null }) => (
                  <tr key={r.nodeid}><td>{r.test_case_ref ?? "-"}</td><td><code>{r.nodeid}</code></td>
                    <td><ResultBadge ok={r.outcome === "passed"} label={r.outcome} /></td><td className="muted">{r.message}</td></tr>
                ))}</tbody>
              </table>
            </details>
          </div>
        )) : <Empty>Tests have not run yet.</Empty>}
      </Section>
      <Section title="Test plan and cases"><ArtefactTable projectId={project.id} items={[...byType("TestPlan"), ...byType("TestCase")]} /></Section>
      <Section title="Defects"><ArtefactTable projectId={project.id} items={byType("Defect")} empty="No defects recorded." /></Section>
      <Section title="Release package and runbook"><ArtefactTable projectId={project.id} items={[...byType("ReleasePackage"), ...byType("Runbook")]} empty="Prepared after the merge is approved." /></Section>
    </>
  );
}
