"use client";

import { ArtefactTable, Empty, Section } from "@/components/Common";
import { Markdown } from "@/components/Markdown";
import { useProject } from "@/components/ProjectContext";
import { api } from "@/lib/api";
import { useData } from "@/lib/useData";
import type { ArtefactSummary } from "@/lib/types";

const TYPES = ["ArchitectureDocument", "ComponentSpecification", "DataModel", "ApiSpecification", "WorkflowSpecification",
  "ArchitectureDecisionRecord"];

export default function ArchitecturePage() {
  const { project, version } = useProject();
  const id = project?.id;
  const artefacts = useData(() => (id ? api.get<ArtefactSummary[]>(`/api/projects/${id}/artefacts?${TYPES.map((t) => `type=${t}`).join("&")}`) : Promise.resolve([])), [id, version]);
  const doc = useData(() => (id ? api.text(`/api/projects/${id}/views/architecture`).catch(() => "") : Promise.resolve("")), [id, version]);
  if (!project) return null;
  return (
    <>
      <Section title="Architecture package">
        <ArtefactTable projectId={project.id} items={artefacts.data ?? []} empty="The architecture is proposed after the requirements baseline is approved." />
      </Section>
      <Section title="Architecture document (assembled view)">
        <p className="muted">Technology choices are restricted to the approved technology catalogue.</p>
        {doc.data ? <Markdown source={doc.data} /> : <Empty>Not available yet.</Empty>}
      </Section>
    </>
  );
}
