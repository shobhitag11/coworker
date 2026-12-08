"use client";

import Link from "next/link";
import { Fragment, useEffect, useState } from "react";

import { Empty, ErrorBox, Section } from "@/components/Common";
import { Markdown } from "@/components/Markdown";
import { useProject } from "@/components/ProjectContext";
import { TicketStatusBadge } from "@/components/TicketPanel";
import { api, formatDate } from "@/lib/api";
import { useData } from "@/lib/useData";
import type { Release, ReleaseChanges, TicketSummary } from "@/lib/types";

type Intent = "bug" | "improve" | "feature";
const FEATURE_KINDS: [string, string, string][] = [
  ["enhancement", "New or improved feature", "Add or extend what the application can do"],
  ["ui_change", "Screen or wording change", "Change how something looks or reads"],
  ["data_change", "Data or rules change", "New fields, validation or business rules"],
  ["configuration", "Configuration", "Settings, lists or reference data"],
];
const FOCUS = ["Readability and structure", "Performance", "Input validation and error handling", "Security hardening", "Remove duplication", "More tests"];
const INTENTS: { id: Intent; title: string; text: string; icon: string }[] = [
  { id: "bug", icon: "🐞", title: "Report a bug", text: "Something does not work. The AI finds the cause, fixes it and adds a test that proves it." },
  { id: "improve", icon: "✨", title: "Improve the code", text: "Same behaviour, better code: cleaner, faster, safer or better tested." },
  { id: "feature", icon: "➕", title: "Add or change a feature", text: "New capability, screen, rule or data field." },
];

function Diff({ data }: { data: ReleaseChanges }) {
  if (!data.compared_with) return <p className="muted">This is the first version; there is nothing to compare with.</p>;
  return (
    <div className="diff">
      <p className="muted small">Changes from {data.compared_with} to {data.version}: {data.files.length} files</p>
      <ul className="diff-files">
        {data.files.map((f) => (
          <li key={f.path}><span className={`diff-status ds-${f.status}`}>{f.status}</span> <code>{f.path}</code>
            <span className="diff-add"> +{f.additions}</span> <span className="diff-del">-{f.deletions}</span></li>
        ))}
      </ul>
      <pre className="diff-patch">{data.patch.split("\n").map((line, i) => (
        <span key={i} className={line.startsWith("+") && !line.startsWith("+++") ? "dl-add" : line.startsWith("-") && !line.startsWith("---") ? "dl-del" : line.startsWith("@@") || line.startsWith("diff ") ? "dl-meta" : ""}>{line + "\n"}</span>
      ))}</pre>
      {data.truncated && <p className="muted small">The patch is shortened; download the version to see everything.</p>}
    </div>
  );
}

export default function ChangesPage() {
  const { project, version, refresh } = useProject();
  const id = project?.id;
  const changes = useData(() => (id ? api.get<TicketSummary[]>(`/api/projects/${id}/changes`) : Promise.resolve([])), [id, version]);
  const releases = useData(() => (id ? api.get<Release[]>(`/api/projects/${id}/releases`) : Promise.resolve([])), [id, version]);
  const [intent, setIntent] = useState<Intent>("bug");
  const [title, setTitle] = useState("");
  const [happened, setHappened] = useState("");
  const [expected, setExpected] = useState("");
  const [steps, setSteps] = useState("");
  const [where, setWhere] = useState("");
  const [focus, setFocus] = useState<string[]>([]);
  const [description, setDescription] = useState("");
  const [featureKind, setFeatureKind] = useState("enhancement");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [submitted, setSubmitted] = useState<TicketSummary | null>(null);
  const [openNotes, setOpenNotes] = useState<string | null>(null);
  const [openDiff, setOpenDiff] = useState<string | null>(null);
  const [diff, setDiff] = useState<ReleaseChanges | null>(null);

  // Links from other pages preselect what the person wants to do (?kind=defect_fix&file=path).
  useEffect(() => {
    const q = new URLSearchParams(window.location.search);
    const kind = q.get("kind");
    if (kind === "defect_fix") setIntent("bug");
    else if (kind === "code_improvement") setIntent("improve");
    else if (kind) setIntent("feature");
    if (q.get("file")) setWhere(q.get("file") ?? "");
  }, []);

  if (!project) return null;
  const canRequest = ["RELEASE_READY", "CLOSED"].includes(project.state) && !project.active_job
    && project.my_roles.some((r) => ["product_owner", "contributor"].includes(r));
  const inFlight = changes.data?.find((c) => !["DONE", "CANCELLED"].includes(c.status));

  function compose(): { kind: string; title: string; description: string } {
    if (intent === "bug") {
      return { kind: "defect_fix", title, description: [
        `**What happened:** ${happened.trim()}`, `**What I expected:** ${expected.trim()}`,
        steps.trim() && `**Steps to reproduce:** ${steps.trim()}`, where.trim() && `**Where (page, file or message):** ${where.trim()}`,
      ].filter(Boolean).join("\n\n") };
    }
    if (intent === "improve") {
      return { kind: "code_improvement", title, description: [
        `**What should be improved:** ${description.trim()}`, focus.length && `**Focus on:** ${focus.join(", ")}`,
        where.trim() && `**Where (file or area):** ${where.trim()}`,
      ].filter(Boolean).join("\n\n") };
    }
    return { kind: featureKind, title, description };
  }

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const created = await api.post<TicketSummary>(`/api/projects/${project!.id}/changes`, compose());
      setSubmitted(created);
      setTitle(""); setDescription(""); setHappened(""); setExpected(""); setSteps(""); setWhere(""); setFocus([]);
      await refresh();
      await changes.reload();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

  async function toggleDiff(v: string) {
    if (openDiff === v) { setOpenDiff(null); return; }
    setOpenDiff(v); setDiff(null);
    try { setDiff(await api.get<ReleaseChanges>(`/api/projects/${project!.id}/releases/${v}/changes`)); }
    catch (e) { setError(e instanceof Error ? e.message : String(e)); }
  }

  return (
    <>
      <Section title="Fix or improve the application">
        <p className="muted">
          Tell the AI team what is wrong or what you want better. The Change Analyst finds the cause and plans the work, the engineers
          change the code on a separate branch, <strong>all existing tests are kept as a regression suite</strong> and new tests are added,
          and the result is released as a new version you can download. The previous version stays available. Every step is tracked on a ticket.
        </p>
        <ErrorBox error={error} />
        {submitted && (
          <p className="notice info">
            Sent. <Link href={`/projects/${project.id}/tickets/${submitted.key}`}>{submitted.key}</Link> is being worked on now; follow it in the
            status bar at the bottom. When it finishes, the new version appears under <em>Versions</em> with exactly what changed.
          </p>
        )}
        {canRequest ? (
          <>
            <div className="intent-grid" role="radiogroup" aria-label="What do you want to do?">
              {INTENTS.map((i) => (
                <button type="button" key={i.id} role="radio" aria-checked={intent === i.id} className={`intent ${intent === i.id ? "active" : ""}`} onClick={() => setIntent(i.id)}>
                  <span className="intent-icon">{i.icon}</span><strong>{i.title}</strong><span className="muted small">{i.text}</span>
                </button>
              ))}
            </div>
            <form onSubmit={submit}>
              <label>Short title<input value={title} onChange={(e) => setTitle(e.target.value)} minLength={5} required
                placeholder={intent === "bug" ? "e.g. Urgent requests are listed last" : intent === "improve" ? "e.g. Validate dates and clean up the request service" : "e.g. Filter the request list by urgency"} /></label>
              {intent === "bug" && (
                <>
                  <label>What happened?<textarea rows={3} value={happened} onChange={(e) => setHappened(e.target.value)} required minLength={10}
                    placeholder="Describe what you saw, including any error message." /></label>
                  <label>What did you expect instead?<textarea rows={2} value={expected} onChange={(e) => setExpected(e.target.value)} required minLength={5} /></label>
                  <label>Steps to reproduce <span className="muted small">(optional)</span><textarea rows={3} value={steps} onChange={(e) => setSteps(e.target.value)}
                    placeholder={"1. Open ...\n2. Click ...\n3. See ..."} /></label>
                  <label>Where <span className="muted small">(optional: page, file or error text)</span><input value={where} onChange={(e) => setWhere(e.target.value)} /></label>
                </>
              )}
              {intent === "improve" && (
                <>
                  <label>What should be improved and why?<textarea rows={4} value={description} onChange={(e) => setDescription(e.target.value)} required minLength={15}
                    placeholder="e.g. The request list is slow with many records, and form validation errors are unclear." /></label>
                  <fieldset className="focus-set"><legend>Focus on <span className="muted small">(optional)</span></legend>
                    {FOCUS.map((f) => (
                      <label key={f} className="focus-chip"><input type="checkbox" checked={focus.includes(f)}
                        onChange={(e) => setFocus(e.target.checked ? [...focus, f] : focus.filter((x) => x !== f))} />{f}</label>
                    ))}
                  </fieldset>
                  <label>Where <span className="muted small">(optional: file or area)</span><input value={where} onChange={(e) => setWhere(e.target.value)} /></label>
                </>
              )}
              {intent === "feature" && (
                <>
                  <label>What should change and why?<textarea rows={5} value={description} onChange={(e) => setDescription(e.target.value)} required minLength={20}
                    placeholder="Describe it from the user's point of view: who needs it, what they should be able to do, and any rules." /></label>
                  <div className="kind-grid" role="radiogroup" aria-label="Type of change">
                    {FEATURE_KINDS.map(([value, label, help]) => (
                      <label key={value} className={`kind ${featureKind === value ? "active" : ""}`}>
                        <input type="radio" name="kind" value={value} checked={featureKind === value} onChange={() => setFeatureKind(value)} />
                        <strong>{label}</strong><span className="muted small">{help}</span>
                      </label>
                    ))}
                  </div>
                </>
              )}
              <button type="submit" disabled={busy}>{busy ? "Sending..." : intent === "bug" ? `Send bug report (fix in version 0.${project.increment + 1}.0)` : `Send to the AI team (version 0.${project.increment + 1}.0)`}</button>
            </form>
          </>
        ) : (
          <p className="notice info">
            {inFlight ? <>Change <Link href={`/projects/${project.id}/tickets/${inFlight.key}`}>{inFlight.key}</Link> is in progress. Follow it on the Board or in the status bar.</>
              : project.active_job ? "Work is running; you can send a request when it finishes."
              : "You can report bugs and request improvements once the application has been released."}
          </p>
        )}
      </Section>

      <Section title="Change requests">
        <ErrorBox error={changes.error} />
        {changes.data?.length ? (
          <table>
            <thead><tr><th>Ticket</th><th>Change</th><th>Type</th><th>Status</th><th>Version</th><th>Requested by</th><th>Opened</th></tr></thead>
            <tbody>
              {changes.data.map((c) => (
                <tr key={c.key}>
                  <td><Link href={`/projects/${project.id}/tickets/${c.key}`}>{c.key}</Link></td><td>{c.title}</td>
                  <td className="muted">{c.labels.find((l) => l !== "change")?.replaceAll("_", " ")}</td>
                  <td><TicketStatusBadge status={c.status} /></td><td>0.{c.increment}.0</td><td>{c.reporter}</td><td className="muted">{formatDate(c.created_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : <Empty>No change requests yet.</Empty>}
      </Section>

      <Section title="Versions" actions={<button className="secondary" onClick={() => api.text(`/api/projects/${project.id}/report`).then((md) => {
        const url = URL.createObjectURL(new Blob([md], { type: "text/markdown" }));
        const a = document.createElement("a"); a.href = url; a.download = `${project.key.toLowerCase()}-handover.md`; a.click(); URL.revokeObjectURL(url);
      })}>Download handover report</button>}>
        <ErrorBox error={releases.error} />
        {releases.data?.length ? (
          <table>
            <thead><tr><th>Version</th><th>Tag</th><th>Commit</th><th>Released</th><th>Change</th><th>Tests</th><th /></tr></thead>
            <tbody>
              {releases.data.map((r) => (
                <Fragment key={r.version}>
                  <tr>
                    <td><strong>{r.version}</strong> {r.current && <span className="badge tone-ok">CURRENT</span>}</td><td><code>{r.tag}</code></td>
                    <td><code>{r.commit_sha.slice(0, 10)}</code></td><td className="muted">{formatDate(r.created_at)}</td>
                    <td>{r.change_ticket ? <Link href={`/projects/${project.id}/tickets/${r.change_ticket}`}>{r.change_ticket}</Link> : "Initial build"}</td>
                    <td>{r.test_execution_ref}</td>
                    <td>
                      <button className="link" onClick={() => setOpenNotes(openNotes === r.version ? null : r.version)}>Release notes</button>{" · "}
                      <button className="link" onClick={() => void toggleDiff(r.version)}>What changed</button>{" · "}
                      <button className="link" onClick={() => api.download(`/api/projects/${project.id}/download?version=${r.version}`, `${project.key.toLowerCase()}-${r.version}.zip`)}>Download (with launcher)</button>
                    </td>
                  </tr>
                  {openNotes === r.version && <tr><td colSpan={7}><Markdown source={r.release_notes_md} /></td></tr>}
                  {openDiff === r.version && <tr><td colSpan={7}>{diff ? <Diff data={diff} /> : <p className="muted">Loading...</p>}</td></tr>}
                </Fragment>
              ))}
            </tbody>
          </table>
        ) : <Empty>No release yet. The first version is released at the end of the build.</Empty>}
      </Section>
    </>
  );
}
