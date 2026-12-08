"use client";

import { useState } from "react";

import { Empty, ErrorBox, Section } from "@/components/Common";
import { useProject } from "@/components/ProjectContext";
import { api, formatDate } from "@/lib/api";
import { useData } from "@/lib/useData";
import type { Chunk, DocumentInfo } from "@/lib/types";

export default function KnowledgePage() {
  const { project } = useProject();
  const id = project?.id;
  const docs = useData(() => (id ? api.get<DocumentInfo[]>(`/api/projects/${id}/documents`) : Promise.resolve([])), [id]);
  const [file, setFile] = useState<File | null>(null);
  const [classification, setClassification] = useState("INTERNAL");
  const [attested, setAttested] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [preview, setPreview] = useState<{ name: string; chunks: Chunk[] } | null>(null);

  if (!project) return null;
  const open = ["DRAFT", "DISCOVERY"].includes(project.state);

  async function upload(event: React.FormEvent) {
    event.preventDefault();
    if (!file) return;
    const form = new FormData();
    form.append("file", file);
    form.append("classification", classification);
    form.append("synthetic_or_approved", String(attested));
    try {
      await api.upload(`/api/projects/${project!.id}/documents`, form);
      setFile(null);
      setError(null);
      (event.target as HTMLFormElement).reset();
      await docs.reload();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  }

  async function show(doc: DocumentInfo) {
    const chunks = await api.get<Chunk[]>(`/api/projects/${project!.id}/documents/${doc.id}/chunks`);
    setPreview({ name: doc.filename, chunks });
  }

  return (
    <>
      <Section title="Upload reference material">
        <p className="muted">
          Business process documents, sample forms, policies, data dictionaries and API specifications
          (.md, .txt, .csv, .json, .yaml, .pdf, .docx). Only synthetic or explicitly approved material may be
          uploaded. Uploaded text is treated as untrusted data by every capability.
        </p>
        <ErrorBox error={error} />
        {open ? (
          <form onSubmit={upload} className="inline-form">
            <input type="file" onChange={(e) => setFile(e.target.files?.[0] ?? null)} required />
            <select value={classification} onChange={(e) => setClassification(e.target.value)}>
              {["PUBLIC", "INTERNAL", "CONFIDENTIAL", "RESTRICTED"].map((c) => <option key={c}>{c}</option>)}
            </select>
            <label className="check"><input type="checkbox" checked={attested} onChange={(e) => setAttested(e.target.checked)} />
              I confirm this material is synthetic or explicitly approved</label>
            <button type="submit" disabled={!file}>Upload</button>
          </form>
        ) : <Empty>Uploads are accepted in DRAFT and DISCOVERY only.</Empty>}
      </Section>
      <Section title="Documents">
        <ErrorBox error={docs.error} />
        {docs.data?.length ? (
          <table>
            <thead><tr><th>File</th><th>Classification</th><th>Size</th><th>Chunks</th><th>Safety</th><th>Uploaded</th><th /></tr></thead>
            <tbody>
              {docs.data.map((d) => (
                <tr key={d.id}>
                  <td>{d.filename}</td><td>{d.classification}</td><td>{(d.size_bytes / 1024).toFixed(1)} KB</td>
                  <td>{d.chunk_count}</td>
                  <td>{d.injection_suspected ? <span className="badge tone-warn">instructions detected</span> : <span className="muted">none flagged</span>}</td>
                  <td className="muted">{formatDate(d.created_at)}</td>
                  <td><button className="link" onClick={() => show(d)}>Preview</button></td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : <Empty>No documents uploaded.</Empty>}
      </Section>
      {preview && (
        <Section title={`Extracted text - ${preview.name}`} actions={<button className="link" onClick={() => setPreview(null)}>Close</button>}>
          {preview.chunks.map((c) => (
            <div key={c.ordinal} className={`chunk ${c.injection_suspected ? "flagged" : ""}`}>
              <div className="muted">chunk {c.ordinal}{c.injection_suspected && " - contains instruction-like text"}</div>
              <pre className="pre">{c.text}</pre>
            </div>
          ))}
        </Section>
      )}
    </>
  );
}
