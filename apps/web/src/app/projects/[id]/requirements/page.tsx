"use client";

import { StatusLegend } from "@/components/Badges";
import { ArtefactTable, Empty, Section } from "@/components/Common";
import { Markdown } from "@/components/Markdown";
import { useProject } from "@/components/ProjectContext";
import { TraceabilityMatrix } from "@/components/Traceability";
import { api } from "@/lib/api";
import { useData } from "@/lib/useData";
import type { ArtefactSummary } from "@/lib/types";

const TYPES = ["Requirement", "Epic", "Feature", "UserStory", "AcceptanceCriterion"];

export default function RequirementsPage() {
  const { project, version } = useProject();
  const id = project?.id;
  const artefacts = useData(() => (id ? api.get<ArtefactSummary[]>(`/api/projects/${id}/artefacts?${TYPES.map((t) => `type=${t}`).join("&")}`) : Promise.resolve([])), [id, version]);
  const prd = useData(() => (id ? api.text(`/api/projects/${id}/views/prd`).catch(() => "") : Promise.resolve("")), [id, version]);
  if (!project) return null;
  return (
    <>
      <StatusLegend />
      <Section title="Requirement artefacts">
        <p className="muted">Open an artefact to review versions and trace links, or to edit it while the requirements baseline is under review.</p>
        {TYPES.map((t) => {
          const items = artefacts.data?.filter((a) => a.type === t) ?? [];
          return items.length ? <div key={t}><h3>{t}</h3><ArtefactTable projectId={project.id} items={items} /></div> : null;
        })}
        {!artefacts.data?.length && <Empty>Requirements are generated after the discovery brief is approved.</Empty>}
      </Section>
      <Section title="Traceability">
        <TraceabilityMatrix projectId={project.id} version={version} />
      </Section>
      <Section title="Product requirements document (assembled view)">
        {prd.data ? <Markdown source={prd.data} /> : <Empty>Not available yet.</Empty>}
      </Section>
    </>
  );
}
