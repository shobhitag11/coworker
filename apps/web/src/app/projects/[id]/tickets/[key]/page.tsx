"use client";

import Link from "next/link";
import { useParams } from "next/navigation";

import { useProject } from "@/components/ProjectContext";
import { TicketPanel } from "@/components/TicketPanel";

export default function TicketPage() {
  const { project } = useProject();
  const { key } = useParams<{ key: string }>();
  if (!project) return null;
  const canEdit = project.my_roles.some((r) => ["product_owner", "contributor", "technical_lead", "engineer", "architect", "qa", "release_owner"].includes(r));
  return (
    <section className="card">
      <p><Link href={`/projects/${project.id}/board`}>← Back to the board</Link></p>
      <TicketPanel projectId={project.id} ticketKey={key} canEdit={canEdit} />
    </section>
  );
}
