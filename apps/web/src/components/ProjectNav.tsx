"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import { useProject } from "./ProjectContext";

type Item = { path: string; label: string; hint: string };
const GROUPS: { name: string; items: Item[] }[] = [
  { name: "Start", items: [
    { path: "overview", label: "Project brief", hint: "Your use case and who is on it" },
    { path: "knowledge", label: "Documents", hint: "Reference material you uploaded" },
    { path: "team", label: "AI team", hint: "The personas built for this use case" },
    { path: "board", label: "Board", hint: "Every ticket and who owns it" },
  ] },
  { name: "Plan", items: [
    { path: "discovery", label: "Discovery", hint: "Questions and the agreed brief" },
    { path: "requirements", label: "Requirements", hint: "What must be built" },
    { path: "architecture", label: "Architecture", hint: "How it will be built" },
    { path: "plan", label: "Delivery plan", hint: "The sequence of tasks" },
  ] },
  { name: "Build", items: [
    { path: "build", label: "Live build", hint: "Watch the agents work" },
    { path: "code", label: "Code", hint: "Browse the generated source" },
    { path: "quality", label: "Quality", hint: "Tests, scans and defects" },
  ] },
  { name: "Release", items: [
    { path: "approvals", label: "Approvals", hint: "Decisions waiting for people" },
    { path: "", label: "Run and download", hint: "Open, download and monitor the app" },
    { path: "changes", label: "Changes", hint: "Modify the released version" },
    { path: "activity", label: "Audit trail", hint: "Everything that happened" },
  ] },
];

// The tab the workflow is currently on, so people always know where the work is.
const CURRENT: Record<string, string> = {
  DRAFT: "overview", DISCOVERY: "discovery", REQUIREMENTS_REVIEW: "requirements", REQUIREMENTS_APPROVED: "architecture",
  ARCHITECTURE_REVIEW: "architecture", ARCHITECTURE_APPROVED: "plan", PLANNING: "plan", DEVELOPMENT: "build", QA: "quality",
  RELEASE_REVIEW: "approvals", RELEASE_READY: "", CLOSED: "",
};

export function ProjectNav() {
  const { project } = useProject();
  const pathname = usePathname();
  if (!project) return null;
  const base = `/projects/${project.id}`;
  const effective = ["BLOCKED", "FAILED", "CHANGES_REQUESTED"].includes(project.state) ? (project.previous_state ?? project.state) : project.state;
  const current = CURRENT[effective];

  return (
    <nav className="side-nav" aria-label="Project sections">
      {GROUPS.map((group) => (
        <div className="side-group" key={group.name}>
          <div className="side-group-name">{group.name}</div>
          {group.items.map((item) => {
            const href = item.path ? `${base}/${item.path}` : base;
            const active = item.path ? pathname.startsWith(href) : pathname === base;
            return (
              <Link key={item.label} href={href} className={`side-link ${active ? "active" : ""}`} title={item.hint}>
                <span className="side-label">{item.label}</span>
                {current === item.path && <span className="side-now" title="The project is here now">now</span>}
                {item.path === "approvals" && project.pending_approvals ? <span className="count">{project.pending_approvals}</span> : null}
              </Link>
            );
          })}
        </div>
      ))}
    </nav>
  );
}
