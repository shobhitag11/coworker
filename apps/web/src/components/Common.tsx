"use client";

import Link from "next/link";
import { Fragment, type ReactNode } from "react";

import type { ArtefactSummary, Finding } from "@/lib/types";

import { StatusBadge } from "./Badges";

export function ErrorBox({ error }: { error: string | null | undefined }) {
  if (!error) return null;
  return <p className="error" role="alert">{error}</p>;
}

export function Section({ title, children, actions }: { title: string; children: ReactNode; actions?: ReactNode }) {
  return (
    <section className="card">
      <div className="row"><h2>{title}</h2>{actions}</div>
      {children}
    </section>
  );
}

export function Empty({ children }: { children: ReactNode }) {
  return <p className="muted">{children}</p>;
}

export function ArtefactTable({ projectId, items, empty }: { projectId: string; items: ArtefactSummary[]; empty?: string }) {
  if (!items.length) return <Empty>{empty ?? "Nothing generated yet."}</Empty>;
  return (
    <table>
      <thead><tr><th>Key</th><th>Type</th><th>Title</th><th>Status</th><th>Version</th><th>Owner</th></tr></thead>
      <tbody>
        {items.map((a) => (
          <tr key={a.id}>
            <td><Link href={`/projects/${projectId}/artefacts/${a.id}`}>{a.key}</Link></td>
            <td className="muted">{a.type}</td>
            <td>{a.title ?? "-"}</td>
            <td><StatusBadge status={a.status} /></td>
            <td>v{a.current_version}</td>
            <td className="muted">{a.owner}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

export function Findings({ findings }: { findings: Finding[] }) {
  if (!findings.length) return <p className="ok-text">No findings.</p>;
  return (
    <ul className="findings">
      {findings.map((f, i) => (
        <li key={i} className={f.severity}>
          <strong>{f.severity === "blocking" ? "Blocking" : "Warning"}</strong> <code>{f.code}</code> {f.message}
        </li>
      ))}
    </ul>
  );
}

export function KeyValue({ items }: { items: [string, ReactNode][] }) {
  return (
    <dl className="kv">
      {items.map(([k, v]) => (
        <Fragment key={k}><dt>{k}</dt><dd>{v || <span className="muted">-</span>}</dd></Fragment>
      ))}
    </dl>
  );
}
