"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useState } from "react";

import { StatusBadge } from "@/components/Badges";
import { ErrorBox, KeyValue, Section } from "@/components/Common";
import { Markdown } from "@/components/Markdown";
import { useProject } from "@/components/ProjectContext";
import { api, formatDate } from "@/lib/api";
import { useData } from "@/lib/useData";
import type { ArtefactDetail } from "@/lib/types";

export default function ArtefactPage() {
  const { project, version, refresh } = useProject();
  const { artefactId } = useParams<{ artefactId: string }>();
  const [selected, setSelected] = useState<number | null>(null);
  const id = project?.id;
  const artefact = useData(() => (id ? api.get<ArtefactDetail>(`/api/projects/${id}/artefacts/${artefactId}${selected ? `/versions/${selected}` : ""}`) : Promise.resolve(null)), [id, artefactId, selected, version]);
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState("");
  const [note, setNote] = useState("");
  const [error, setError] = useState<string | null>(null);

  if (!project || !artefact.data) return <ErrorBox error={artefact.error} />;
  const a = artefact.data;
  const markdown = a.content.content_md ?? a.content.release_notes_md;

  async function save() {
    try {
      const content = JSON.parse(draft);
      await api.put(`/api/projects/${project!.id}/artefacts/${a.id}`, { content, note: note || null });
      setEditing(false);
      setError(null);
      setSelected(null);
      await artefact.reload();
      await refresh();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  }

  return (
    <>
      <Section title={`${a.key} - ${a.type}`} actions={<span><StatusBadge status={a.status} /> v{a.current_version}</span>}>
        <KeyValue items={[["Title", a.title], ["Owner", a.owner], ["Updated", formatDate(a.updated_at)],
          ["Sources", a.source_refs.map((r) => `${r.kind}:${r.ref}`).join(", ")]]} />
        {a.editable && !editing && !selected && (
          <button onClick={() => { setDraft(JSON.stringify(a.content, null, 2)); setEditing(true); }}>Edit</button>
        )}
        {!a.editable && <p className="muted">Editable only while its gate is under review and no job is running. Evidence artefacts are never editable.</p>}
      </Section>
      <ErrorBox error={error} />
      {editing ? (
        <Section title="Edit content (validated against the artefact schema on save)">
          <textarea className="code" rows={24} value={draft} onChange={(e) => setDraft(e.target.value)} />
          <label>Change note<input value={note} onChange={(e) => setNote(e.target.value)} /></label>
          <button onClick={save}>Save new version</button>{" "}
          <button className="secondary" onClick={() => setEditing(false)}>Cancel</button>
        </Section>
      ) : (
        <Section title={selected ? `Content (version ${selected})` : "Content"}>
          {markdown && <Markdown source={markdown} />}
          <pre className="code">{JSON.stringify(a.content, null, 2)}</pre>
        </Section>
      )}
      <div className="grid-2">
        <Section title="Traces to">
          <ul>{a.traces_to.map((l) => <li key={`${l.relation}-${l.artefact_id}`}><span className="muted">{l.relation}</span> <Link href={`/projects/${project.id}/artefacts/${l.artefact_id}`}>{l.key}</Link> <span className="muted">{l.type}</span></li>)}</ul>
          {!a.traces_to.length && <p className="muted">None</p>}
        </Section>
        <Section title="Traced from">
          <ul>{a.traced_from.map((l) => <li key={`${l.relation}-${l.artefact_id}`}><Link href={`/projects/${project.id}/artefacts/${l.artefact_id}`}>{l.key}</Link> <span className="muted">{l.type} ({l.relation})</span></li>)}</ul>
          {!a.traced_from.length && <p className="muted">None</p>}
        </Section>
      </div>
      <Section title="Version history">
        <table className="dense">
          <thead><tr><th>Version</th><th>Created</th><th>By</th><th>Note</th><th>Hash</th><th /></tr></thead>
          <tbody>{a.versions.map((v) => (
            <tr key={v.version}><td>v{v.version}</td><td className="muted">{formatDate(v.created_at)}</td>
              <td>{v.created_by_type}:{v.created_by.slice(0, 18)}</td><td>{v.change_note ?? "-"}</td><td><code>{v.content_hash.slice(0, 12)}</code></td>
              <td><button className="link" onClick={() => setSelected(v.version === a.current_version && !selected ? null : v.version)}>View</button></td></tr>
          ))}</tbody>
        </table>
      </Section>
    </>
  );
}
