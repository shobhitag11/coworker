import { agentColor, initials } from "@/lib/ticketing";

/** `kind` tells AI agents from people at a glance; `active` adds a pulsing ring while someone is working. */
export function Avatar({ name, agentKey, size = 28, kind = "agent", active = false }:
  { name: string; agentKey?: string; size?: number; kind?: "agent" | "person"; active?: boolean }) {
  return (
    <span className={`avatar ${kind === "person" ? "avatar-person" : ""} ${active ? "avatar-active" : ""}`}
      title={`${name}${kind === "agent" ? " (AI agent)" : ""}`}
      style={{ width: size, height: size, background: agentColor(agentKey), fontSize: size * 0.4 }}>
      {initials(name)}
    </span>
  );
}
