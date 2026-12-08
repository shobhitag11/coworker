// The project a person was last working in, so the home page can offer a way back to it.
const KEY = "coworker.lastProject";

export interface LastProject { id: string; key: string; name: string }

export function rememberProject(project: LastProject): void {
  if (typeof window !== "undefined") window.localStorage.setItem(KEY, JSON.stringify(project));
}

export function lastProject(): LastProject | null {
  if (typeof window === "undefined") return null;
  try {
    return JSON.parse(window.localStorage.getItem(KEY) ?? "null") as LastProject | null;
  } catch {
    return null;
  }
}

export function forgetProject(): void {
  if (typeof window !== "undefined") window.localStorage.removeItem(KEY);
}
