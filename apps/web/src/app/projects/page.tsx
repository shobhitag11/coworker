"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { StateBadge } from "@/components/Badges";
import { ErrorBox } from "@/components/Common";
import { api, formatDate } from "@/lib/api";
import { forgetProject, lastProject, type LastProject } from "@/lib/lastProject";
import { useData } from "@/lib/useData";
import type { Health, Project, ProjectSummary } from "@/lib/types";

const EXAMPLES = [
  { icon: "🛠", title: "Equipment loan tracker", blurb: "Request, approve and track equipment loans.", text: "Build an equipment loan tracker for our engineering teams: staff can browse available equipment, request a loan with start and due dates, managers approve or reject requests, and everyone can see overdue loans on a dashboard." },
  { icon: "📣", title: "Customer complaints", blurb: "Log, assign and resolve customer complaints.", text: "Build a customer complaint management app for a utility: agents log complaints with category and severity, complaints are assigned to a resolution team by category, teams update status with notes, and supervisors see open complaints by age." },
  { icon: "🗓", title: "Meeting room booking", blurb: "Book rooms by the hour with no double bookings.", text: "Build a meeting room booking system: employees see rooms and their availability by day, book a slot with a purpose, cannot double-book, can cancel their own bookings, and admins manage rooms and capacity." },
];

const STEPS = [
  ["Describe it", "Say who uses it and what it must do."],
  ["The AI team builds", "Requirements, design, code and tests."],
  ["Checked end to end", "It is run and tried like a real user."],
  ["Use it", "Open it live, download it, or ask for changes."],
];

export default function ProjectsPage() {
  const router = useRouter();
  const projects = useData(() => api.get<ProjectSummary[]>("/api/projects"));
  const health = useData(() => api.get<Health>("/api/health"));
  const [useCase, setUseCase] = useState("");
  const [name, setName] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [starting, setStarting] = useState(false);
  const [resume, setResume] = useState<LastProject | null>(null);

  useEffect(() => setResume(lastProject()), []);
  // Forget a remembered project that no longer exists.
  const known = projects.data;
  const resumable = resume && known?.some((p) => p.id === resume.id) ? resume : null;
  useEffect(() => {
    if (resume && known && !known.some((p) => p.id === resume.id)) forgetProject();
  }, [resume, known]);

  async function build(event: React.FormEvent) {
    event.preventDefault();
    setStarting(true);
    setError(null);
    try {
      const project = await api.post<Project>("/api/builds", {
        use_case: useCase, name: name.trim() || null, autonomy: "autonomous",
      });
      router.push(`/projects/${project.id}`);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
      setStarting(false);
    }
  }

  const ready = useCase.trim().length >= 30;
  return (
    <div className="home">
      {resumable && (
        <Link href={`/projects/${resumable.id}`} className="home-resume">
          <span>↩ Continue where you left off</span>
          <strong>{resumable.key} · {resumable.name}</strong>
          <span className="go">Open →</span>
        </Link>
      )}

      <section className="home-hero">
        <p className="eyebrow">EY Digital Co-worker</p>
        <h1>What should we build today?</h1>
        <p className="lead">Describe your idea in plain words. An AI team designs it, builds it, tests it and starts it for you, live.</p>

        {health.data?.model && !health.data.model.configured && (
          <p className="notice bad">The AI service is not set up yet. Add the API key to <code>.env</code> and restart the API and worker before starting a build.</p>
        )}
        {health.data?.builder && !health.data.builder.ready && (
          <p className="notice bad">Builds cannot run yet: {health.data.builder.problem}. After fixing, no restart is needed.</p>
        )}
        <ErrorBox error={error} />

        <form className="composer" onSubmit={build}>
          <label htmlFor="use-case" className="sr-only">Your use case</label>
          <textarea id="use-case" rows={5} required minLength={30} value={useCase} onChange={(e) => setUseCase(e.target.value)}
            placeholder="Example: Build an app where employees book meeting rooms, cannot double-book, and admins manage the rooms…" />
          <div className="composer-bar">
            <input className="name-input" placeholder="Project name (optional)" value={name} onChange={(e) => setName(e.target.value)} />
            <span className={`hint ${ready ? "ok" : ""}`}>
              {ready ? "Ready to build" : `Add a few more details (${Math.max(0, 30 - useCase.trim().length)} more characters)`}
            </span>
            <button type="submit" className="build-btn" disabled={starting || !ready}>
              {starting ? "Starting…" : "Build it →"}
            </button>
          </div>
        </form>

        <div className="try">
          <span>Or start from an example</span>
          <div className="example-grid">
            {EXAMPLES.map((example) => (
              <button type="button" key={example.title} className="example" onClick={() => setUseCase(example.text)}>
                <span className="icon" aria-hidden>{example.icon}</span>
                <strong>{example.title}</strong>
                <small>{example.blurb}</small>
              </button>
            ))}
          </div>
        </div>
      </section>

      <ol className="how-steps">
        {STEPS.map(([title, text], i) => (
          <li key={title}><span className="num">{i + 1}</span><div><strong>{title}</strong><small>{text}</small></div></li>
        ))}
      </ol>

      <section className="home-builds">
        <h2>Your builds</h2>
        <ErrorBox error={projects.error} />
        {projects.data?.length ? (
          <div className="build-grid">
            {projects.data.map((p) => (
              <Link key={p.id} href={`/projects/${p.id}`} className="build-card">
                <div className="top"><span className="key">{p.key}</span><StateBadge state={p.state} />{p.paused && <span className="badge tone-warn">PAUSED</span>}</div>
                <strong>{p.name}</strong>
                <small>Updated {formatDate(p.updated_at)}</small>
              </Link>
            ))}
          </div>
        ) : <p className="muted">No builds yet. Describe your first idea above.</p>}
      </section>
    </div>
  );
}
