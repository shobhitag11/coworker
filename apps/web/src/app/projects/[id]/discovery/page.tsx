"use client";

import Link from "next/link";
import { useState } from "react";

import { StatusBadge } from "@/components/Badges";
import { Empty, ErrorBox, Section } from "@/components/Common";
import { useProject } from "@/components/ProjectContext";
import { api } from "@/lib/api";
import { useData } from "@/lib/useData";
import type { ArtefactDetail, ArtefactSummary, Json, Question } from "@/lib/types";

function BriefView({ brief }: { brief: Json }) {
  const list = (items: string[]) => (items?.length ? <ul>{items.map((s, i) => <li key={i}>{s}</li>)}</ul> : <p className="muted">None</p>);
  return (
    <div className="brief">
      <h3>{brief.title}</h3>
      <p className="pre">{brief.problem_statement}</p>
      <h4>Business objectives</h4>
      <ul>{brief.business_objectives.map((o: Json) => <li key={o.id}><code>{o.id}</code> {o.statement}</li>)}</ul>
      <h4>Users</h4>
      <ul>{brief.users.map((u: Json) => <li key={u.role}><strong>{u.role}</strong> - {u.description}</li>)}</ul>
      <div className="grid-2">
        <div><h4>In scope</h4>{list(brief.in_scope)}</div>
        <div><h4>Out of scope</h4>{list(brief.out_of_scope)}</div>
        <div><h4>Constraints</h4>{list(brief.constraints)}</div>
        <div><h4>Success measures</h4>{list(brief.success_measures)}</div>
      </div>
      <h4>Assumptions</h4>
      {brief.assumptions.length ? (
        <ul>{brief.assumptions.map((a: Json) => (
          <li key={a.id}><code>{a.id}</code> {a.statement} <span className="muted">[{a.source_refs.map((r: Json) => `${r.kind}:${r.ref}`).join(", ")}]</span></li>
        ))}</ul>
      ) : <p className="muted">None</p>}
      <h4>Open issues</h4>
      {brief.open_issues.length ? (
        <ul>{brief.open_issues.map((i: Json) => <li key={i.id}><code>{i.id}</code> {i.description} {i.blocking && <span className="badge tone-warn">blocking</span>}</li>)}</ul>
      ) : <p className="muted">None</p>}
    </div>
  );
}

export default function DiscoveryPage() {
  const { project, version, refresh } = useProject();
  const id = project?.id;
  const questions = useData(() => (id ? api.get<Question[]>(`/api/projects/${id}/questions`) : Promise.resolve([])), [id, version]);
  const brief = useData(async () => {
    if (!id) return null;
    const list = await api.get<ArtefactSummary[]>(`/api/projects/${id}/artefacts?type=UseCaseBrief`);
    return list.length ? api.get<ArtefactDetail>(`/api/projects/${id}/artefacts/${list[0].id}`) : null;
  }, [id, version]);
  const [drafts, setDrafts] = useState<Record<string, string>>({});
  const [error, setError] = useState<string | null>(null);

  if (!project) return null;
  const canAnswer = project.state === "DISCOVERY" && !project.active_job;

  async function save(question: Question) {
    try {
      await api.put(`/api/projects/${project!.id}/questions/${question.id}`, { answer: drafts[question.id] ?? question.answer ?? "" });
      setError(null);
      await questions.reload();
      await refresh();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  }

  const open = questions.data?.filter((q) => q.status === "OPEN") ?? [];
  return (
    <>
      <Section title="Clarifying questions">
        <p className="muted">
          The Discovery capability asks about material unknowns. Blocking questions must be answered before the
          brief can be approved. When you have answered, choose <strong>Submit answers</strong> above.
        </p>
        <ErrorBox error={error ?? questions.error} />
        {questions.data?.length ? questions.data.map((q) => (
          <div key={q.id} className={`question ${q.status.toLowerCase()}`}>
            <div className="row">
              <strong><code>{q.key}</code> {q.question}</strong>
              <span>{q.blocking && <span className="badge tone-warn">blocking</span>} <span className="badge tone-neutral">{q.category.replaceAll("_", " ")}</span> <span className="badge tone-neutral">{q.status}</span></span>
            </div>
            <p className="muted">Why: {q.rationale}</p>
            {canAnswer ? (
              <div className="inline-form">
                <textarea rows={2} defaultValue={q.answer ?? ""} onChange={(e) => setDrafts({ ...drafts, [q.id]: e.target.value })} />
                <button onClick={() => save(q)}>{q.answer ? "Update answer" : "Save answer"}</button>
              </div>
            ) : q.answer ? <p><strong>Answer:</strong> {q.answer}</p> : null}
          </div>
        )) : <Empty>{project.state === "DRAFT" ? "Start discovery to receive clarifying questions." : "No questions."}</Empty>}
        {open.length > 0 && <p className="muted">{open.length} question(s) open.</p>}
      </Section>
      <Section title="Use-case brief" actions={brief.data && <span><StatusBadge status={brief.data.status} /> v{brief.data.current_version} <Link href={`/projects/${project.id}/artefacts/${brief.data.id}`}>details</Link></span>}>
        <ErrorBox error={brief.error} />
        {brief.data ? <BriefView brief={brief.data.content} /> : <Empty>No brief yet.</Empty>}
      </Section>
    </>
  );
}
