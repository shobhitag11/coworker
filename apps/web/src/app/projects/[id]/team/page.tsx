"use client";

import Link from "next/link";

import { Empty, Section } from "@/components/Common";
import { useProject } from "@/components/ProjectContext";
import { AgentCard, PeopleTable, PersonaSummary } from "@/components/TeamRoster";
import { TeamMemory } from "@/components/TeamMemory";
import { api } from "@/lib/api";
import { useData } from "@/lib/useData";
import type { TicketDetail, TicketSummary } from "@/lib/types";

export default function TeamPage() {
  const { project, agents } = useProject();
  const id = project?.id;
  const rationale = useData(async () => {
    if (!id) return null;
    const epics = await api.get<TicketSummary[]>(`/api/projects/${id}/tickets?type=epic`);
    if (!epics.length) return null;
    const detail = await api.get<TicketDetail>(`/api/projects/${id}/tickets/${epics[0].key}`);
    return detail.comments.find((c) => c.body.startsWith("Team rationale:"))?.body.replace("Team rationale: ", "") ?? null;
  }, [id, agents.length]);
  if (!project) return null;

  return (
    <>
      <Section title="Personas built for this use case">
        <p className="muted">
          When the build starts, the Delivery Lead reads your use case and creates the team it needs: how many people, which roles
          and what each is responsible for. Different use cases get different teams. Each persona works through the tickets on the{" "}
          <Link href={`/projects/${project.id}/board`}>Board</Link>.
        </p>
        {rationale.data && <p className="callout"><strong>Why this team:</strong> {rationale.data}</p>}
        <PersonaSummary />
      </Section>

      <Section title="AI delivery team">
        <p className="muted small">
          These are AI agents. Use <em>Edit name and details</em> on a card to rename them or change their role title and work
          email (@ey.com or @gds.ey.com). New names also replace the old ones in ticket comments and history.
        </p>
        {agents.length ? (
          <div className="team-grid">{agents.map((a) => <AgentCard key={a.id} agent={a} />)}</div>
        ) : <Empty>{project.state === "DRAFT" ? "The team is formed when the build starts." : "The Delivery Lead is forming the team..."}</Empty>}
      </Section>

      <Section title="Everyone on this project">
        <p className="muted small">
          One list: the AI agents who do the work and the people who approve it (requirements, architecture, plan, release).
          Names and work emails can be edited here; the new name also appears in tickets, comments and history.
        </p>
        <PeopleTable />
      </Section>
      <TeamMemory />
    </>
  );
}
