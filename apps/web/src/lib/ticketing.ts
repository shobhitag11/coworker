import type { TicketStatus, TicketSummary } from "./types";

export const COLUMNS: { status: TicketStatus; label: string }[] = [
  { status: "BACKLOG", label: "Backlog" }, { status: "TODO", label: "To do" },
  { status: "IN_PROGRESS", label: "In progress" }, { status: "IN_REVIEW", label: "In review" },
  { status: "BLOCKED", label: "Blocked" }, { status: "DONE", label: "Done" },
];

export const TYPE_ICON: Record<TicketSummary["type"], string> = {
  epic: "◆", story: "▤", task: "✓", bug: "●", change: "⇄",
};

export const PRIORITY_LABEL: Record<string, string> = { highest: "Highest", high: "High", medium: "Medium", low: "Low" };

/** Stable pastel colour per agent so people are recognisable across the board. */
export function agentColor(key: string | undefined): string {
  const palette = ["#ffe600", "#a8d5ba", "#b6c9f0", "#f3b9a7", "#d9c2f0", "#9fd8e0", "#f0d79a", "#c9d6a3"];
  const index = key ? parseInt(key.replace(/\D/g, "") || "0", 10) : 0;
  return palette[index % palette.length];
}

export function initials(name: string): string {
  return name.split(/\s+/).map((p) => p[0]).slice(0, 2).join("").toUpperCase();
}
