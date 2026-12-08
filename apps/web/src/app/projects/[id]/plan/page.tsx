"use client";

import { ArtefactTable, Empty, Section } from "@/components/Common";
import { Markdown } from "@/components/Markdown";
import { useProject } from "@/components/ProjectContext";
import { api } from "@/lib/api";
import { useData } from "@/lib/useData";
import type { ArtefactSummary } from "@/lib/types";

export default function PlanPage() {
  const { project, version } = useProject();
  const id = project?.id;
  const tasks = useData(() => (id ? api.get<ArtefactSummary[]>(`/api/projects/${id}/artefacts?type=EngineeringTask`) : Promise.resolve([])), [id, version]);
  const backlog = useData(() => (id ? api.text(`/api/projects/${id}/views/backlog`).catch(() => "") : Promise.resolve("")), [id, version]);
  if (!project) return null;
  return (
    <>
      <Section title="Delivery plan">
        <p className="muted">Tasks of the first milestone are built next, in dependency order, once the technical lead approves the plan.</p>
        {backlog.data ? <Markdown source={backlog.data} /> : <Empty>The plan is created after the architecture is approved.</Empty>}
      </Section>
      <Section title="Engineering tasks">
        <ArtefactTable projectId={project.id} items={tasks.data ?? []} />
      </Section>
    </>
  );
}
