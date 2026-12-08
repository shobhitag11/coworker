"use client";

import { useState } from "react";

import { api } from "@/lib/api";
import { useData } from "@/lib/useData";
import type { Lesson, MemorySummary } from "@/lib/types";

import { Empty, ErrorBox, Section } from "./Common";

/** What the team has learned from fixing problems, and whether builds need less rework over time. */
export function TeamMemory() {
  const lessons = useData(() => api.get<Lesson[]>("/api/lessons"), []);
  const summary = useData(() => api.get<MemorySummary>("/api/lessons/summary"), []);
  const [error, setError] = useState<string | null>(null);

  async function update(lesson: Lesson, change: Partial<Pick<Lesson, "pinned" | "disabled">>) {
    try {
      await api.patch(`/api/lessons/${lesson.id}`, change);
      setError(null);
      await Promise.all([lessons.reload(), summary.reload()]);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  }

  const builds = summary.data?.builds ?? [];
  const worst = Math.max(1, ...builds.map((b) => b.rework_rounds));

  return (
    <Section title="What the team has learned">
      <p className="muted small">
        When a fix is verified (the problem is gone in the next test round) the team remembers it. Before fixing something similar
        later, the engineers are shown these lessons, including what did not work. Pin a lesson to always offer it, or disable one
        that is wrong.
      </p>
      <ErrorBox error={error ?? lessons.error} />
      {summary.data && (
        <div className="memory-stats">
          <span><strong>{summary.data.total}</strong> lessons</span>
          <span><strong>{summary.data.helped}</strong> confirmed helpful</span>
          <span><strong>{summary.data.pinned}</strong> pinned</span>
        </div>
      )}
      {builds.length > 0 && (
        <div className="rework-trend" aria-label="Rework rounds per finished build">
          <span className="muted small">Rework rounds per build (lower is better)</span>
          <div className="trend-bars">
            {builds.map((b, i) => (
              <div key={`${b.project}-${i}`} className="trend-bar" title={`${b.project}: ${b.rework_rounds} rework round(s)`}>
                <div style={{ height: `${Math.max(6, (b.rework_rounds / worst) * 44)}px` }} />
                <span>{b.rework_rounds}</span>
              </div>
            ))}
          </div>
        </div>
      )}
      {lessons.data && lessons.data.length === 0 && (
        <Empty>No lessons yet. They appear after a build needed rework and the fix was verified.</Empty>
      )}
      <ul className="lesson-list">
        {lessons.data?.map((l) => (
          <li key={l.id} className={`lesson ${l.disabled ? "off" : ""}`}>
            <div className="row">
              <strong>{l.symptom}</strong>
              <span>
                {l.pinned && <span className="badge tone-warn">PINNED</span>}
                <span className="badge tone-neutral">{l.capability}</span>
              </span>
            </div>
            <div><span className="muted small">What fixed it:</span> {l.fix}</div>
            {l.failed_attempts.length > 0 && (
              <div className="muted small">Did not work: {l.failed_attempts.join("; ")}</div>
            )}
            <div className="row">
              <span className="muted small">
                From {l.source_project || "an earlier build"} · used {l.times_used}× · helped {l.times_helped}×
              </span>
              <span className="actions">
                <button className="secondary" onClick={() => update(l, { pinned: !l.pinned })}>{l.pinned ? "Unpin" : "Pin"}</button>
                <button className="secondary" onClick={() => update(l, { disabled: !l.disabled })}>
                  {l.disabled ? "Enable" : "Disable"}
                </button>
              </span>
            </div>
          </li>
        ))}
      </ul>
    </Section>
  );
}
