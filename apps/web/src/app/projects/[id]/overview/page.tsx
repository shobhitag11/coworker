"use client";

import Link from "next/link";

import { ErrorBox, KeyValue, Section } from "@/components/Common";
import { useProject } from "@/components/ProjectContext";
import { api } from "@/lib/api";
import { useData } from "@/lib/useData";
import { PeopleTable, PersonaSummary } from "@/components/TeamRoster";
import type { Metrics } from "@/lib/types";

function pct(value: number | null | undefined) {
  return value === null || value === undefined ? "n/a" : `${value}%`;
}

export default function OverviewPage() {
  const { project, version } = useProject();
  const id = project?.id;
  const metrics = useData(() => (id ? api.get<Metrics>(`/api/projects/${id}/metrics`) : Promise.resolve(null)), [id, version]);
  if (!project) return null;

  const m = metrics.data;
  return (
    <div className="grid-2">
      <Section title="Business brief">
        <KeyValue items={[
          ["Problem", <span className="pre" key="p">{project.problem_statement}</span>],
          ["Desired outcome", project.desired_outcome], ["Users", project.target_users],
          ["Constraints", project.constraints], ["Systems", project.systems],
          ["Success measures", project.success_measures], ["Increment", String(project.increment)],
          ["My roles", project.my_roles.join(", ")],
        ]} />
      </Section>
      <Section title="Co-worker metrics">
        <p className="muted">Computed from recorded artefacts, gates and executions (README section 11).</p>
        <ErrorBox error={metrics.error} />
        {m && (
          <KeyValue items={[
            ["Requirements with stories", pct(m.traceability_coverage.requirements_with_stories_pct)],
            ["Stories with acceptance criteria", pct(m.traceability_coverage.stories_with_acceptance_criteria_pct)],
            ["Stories with tasks (plan coverage)", pct(m.traceability_coverage.stories_with_tasks_pct)],
            ["Acceptance criteria with tests", pct(m.traceability_coverage.acceptance_criteria_with_tests_pct)],
            ["In-scope criteria passing", pct(m.traceability_coverage.in_scope_acceptance_criteria_passing_pct)],
            ["Story acceptance rate (no human edits)", pct(m.story_acceptance_rate_pct)],
            ["Build success rate", pct(m.build_success_rate_pct)],
            ["Test pass rate (latest execution)", pct(m.test_pass_rate_pct)],
            ["Unresolved security findings", String(m.unresolved_security_findings)],
            ["Human interventions", Object.entries(m.human_interventions).map(([k, v]) => `${k.replaceAll("_", " ")}: ${v}`).join(" | ")],
          ]} />
        )}
        {m && m.cost_and_latency_by_capability.length > 0 && (
          <table>
            <thead><tr><th>Capability</th><th>Model calls</th><th>Prompt tokens</th><th>Completion tokens</th><th>Model latency</th></tr></thead>
            <tbody>
              {m.cost_and_latency_by_capability.map((row) => (
                <tr key={row.capability}><td>{row.capability}</td><td>{row.model_calls}</td><td>{row.prompt_tokens}</td>
                  <td>{row.completion_tokens}</td><td>{row.model_latency_ms} ms</td></tr>
              ))}
            </tbody>
          </table>
        )}
      </Section>
      <Section title="Team and roles">
        <p className="muted">
          The AI personas built for this use case, and the people who approve each step. This is the same roster as the{" "}
          <Link href={`/projects/${project.id}/team`}>Team tab</Link>; edit names there.
        </p>
        <PersonaSummary />
        <h3 className="small-h" style={{ marginTop: 16 }}>Everyone on this project</h3>
        <PeopleTable />
      </Section>
    </div>
  );
}
