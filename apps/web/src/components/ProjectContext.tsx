"use client";

import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react";

import { api } from "@/lib/api";
import { rememberProject } from "@/lib/lastProject";
import type { Agent, Member, Now, Project } from "@/lib/types";

interface ProjectContextValue {
  project: Project | null;
  error: string | null;
  /** Incremented whenever workflow state changes; pages include it in their data keys. */
  version: number;
  refresh: () => Promise<void>;
  setProject: (p: Project) => void;
  /** The project's AI team, human members and what is being worked on right now (one shared copy). */
  agents: Agent[];
  members: Member[];
  now: Now | null;
  reloadTeam: () => Promise<void>;
}

const Ctx = createContext<ProjectContextValue | null>(null);

export function ProjectProvider({ projectId, children }: { projectId: string; children: ReactNode }) {
  const [project, setProjectState] = useState<Project | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [version, setVersion] = useState(0);
  const signature = useRef<string>("");
  const [agents, setAgents] = useState<Agent[]>([]);
  const [members, setMembers] = useState<Member[]>([]);
  const [now, setNow] = useState<Now | null>(null);

  const apply = useCallback((p: Project) => {
    const next = `${p.state}|${p.active_job?.id ?? ""}|${p.active_job?.status ?? ""}|${p.pending_approvals}|${p.paused}`;
    if (next !== signature.current) {
      signature.current = next;
      setVersion((v) => v + 1);
    }
    setProjectState(p);
  }, []);

  const refresh = useCallback(async () => {
    try {
      apply(await api.get<Project>(`/api/projects/${projectId}`));
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  }, [apply, projectId]);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  useEffect(() => {
    if (project) rememberProject({ id: project.id, key: project.key, name: project.name });
  }, [project?.id, project?.key, project?.name]); // eslint-disable-line react-hooks/exhaustive-deps

  const reloadTeam = useCallback(async () => {
    try {
      const [a, m] = await Promise.all([api.get<Agent[]>(`/api/projects/${projectId}/team`),
        api.get<Member[]>(`/api/projects/${projectId}/members`)]);
      setAgents(a);
      setMembers(m);
    } catch { /* the page that needs the roster shows its own error */ }
  }, [projectId]);

  // The roster changes with workflow state (team formed, tickets moved); reload when it does.
  useEffect(() => {
    void reloadTeam();
  }, [reloadTeam, version]);

  // While a job runs, people join the team and tickets change hands: keep the roster fresh.
  const working = Boolean(project?.active_job);
  useEffect(() => {
    if (!working) return;
    const timer = window.setInterval(() => void reloadTeam(), 2500);
    return () => window.clearInterval(timer);
  }, [working, reloadTeam]);

  // Status bar feed: quick while a job runs, slow otherwise.
  const running = Boolean(project?.active_job);
  useEffect(() => {
    let stop = false;
    const load = async () => {
      try {
        const data = await api.get<Now>(`/api/projects/${projectId}/now`);
        if (!stop) setNow(data);
      } catch { /* status bar is best effort */ }
    };
    void load();
    const timer = window.setInterval(() => void load(), running ? 2000 : 15000);
    return () => { stop = true; window.clearInterval(timer); };
  }, [projectId, running, version]);

  // Poll while a job is queued or running so progress is visible (README section 4).
  useEffect(() => {
    if (!project?.active_job) return;
    const timer = window.setInterval(() => void refresh(), 2500);
    return () => window.clearInterval(timer);
  }, [project?.active_job, refresh]);

  return <Ctx.Provider value={{ project, error, version, refresh, setProject: apply, agents, members, now, reloadTeam }}>{children}</Ctx.Provider>;
}

export function useProject(): ProjectContextValue {
  const value = useContext(Ctx);
  if (!value) throw new Error("useProject must be used inside ProjectProvider");
  return value;
}
