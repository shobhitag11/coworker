"use client";

import Link from "next/link";
import { useState } from "react";

import { Empty, ErrorBox, Section } from "@/components/Common";
import { useProject } from "@/components/ProjectContext";
import { api } from "@/lib/api";
import { useData } from "@/lib/useData";
import type { DownloadStatus, FileListing } from "@/lib/types";

export default function CodePage() {
  const { project, version } = useProject();
  const id = project?.id;
  const listing = useData(() => (id ? api.get<FileListing>(`/api/projects/${id}/files`).catch(() => null) : Promise.resolve(null)), [id, version]);
  const download = useData(() => (id ? api.get<DownloadStatus>(`/api/projects/${id}/download-status`) : Promise.resolve(null)), [id, version]);
  const [selected, setSelected] = useState<string | null>(null);
  const [content, setContent] = useState<string>("");
  const [error, setError] = useState<string | null>(null);
  const [filter, setFilter] = useState("");

  if (!project) return null;

  async function open(path: string) {
    setSelected(path);
    try {
      const file = await api.get<{ content: string }>(`/api/projects/${project!.id}/files/content?path=${encodeURIComponent(path)}`);
      setContent(file.content);
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  }

  const files = (listing.data?.files ?? []).filter((f) => f.toLowerCase().includes(filter.toLowerCase()));
  return (
    <Section title={`Generated code${listing.data ? ` (${listing.data.ref})` : ""}`}
      actions={listing.data && <button className="secondary" disabled={!download.data?.ready}
        title={download.data?.ready ? "Download the tested, released code" : (download.data?.reasons ?? ["Checking..."]).join(" ")}
        onClick={() => api.download(`/api/projects/${project.id}/download`, `${project.key.toLowerCase()}.zip`).catch((e) => setError(String(e)))}>Download .zip</button>}>
      <ErrorBox error={error} />
      {download.data && !download.data.ready && <p className="notice warn small">Download is locked until the build goes smoothly: {download.data.reasons.join(" ")}</p>}
      {!listing.data ? <Empty>No code has been generated yet.</Empty> : (
        <div className="code-browser">
          <div className="file-list">
            <input placeholder="Filter files" value={filter} onChange={(e) => setFilter(e.target.value)} />
            {files.map((f) => (
              <button key={f} className={`file-item ${f === selected ? "active" : ""}`} onClick={() => open(f)}>
                <span className="muted">{f.includes("/") ? f.slice(0, f.lastIndexOf("/") + 1) : ""}</span>{f.split("/").pop()}
              </button>
            ))}
          </div>
          <div className="file-view">
            {selected ? (<><div className="muted">{selected}{" "}
              <Link href={`/projects/${project.id}/changes?kind=defect_fix&file=${encodeURIComponent(selected)}`}>Report a bug here</Link>{" · "}
              <Link href={`/projects/${project.id}/changes?kind=code_improvement&file=${encodeURIComponent(selected)}`}>Suggest an improvement</Link></div><pre className="code">{content}</pre></>) : <Empty>Select a file.</Empty>}
          </div>
        </div>
      )}
    </Section>
  );
}
