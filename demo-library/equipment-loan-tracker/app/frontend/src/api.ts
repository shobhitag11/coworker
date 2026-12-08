// Minimal JSON client for the backend API (same origin, routes under /api).
// The signed-in person is sent on every request as X-User-Id.
let currentUserId: number | null = Number(localStorage.getItem("userId")) || null;

export function setCurrentUser(id: number | null): void {
  currentUserId = id;
  if (id === null) localStorage.removeItem("userId");
  else localStorage.setItem("userId", String(id));
}

export function getCurrentUserId(): number | null {
  return currentUserId;
}

export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const headers: Record<string, string> = { "Content-Type": "application/json" };
  if (currentUserId !== null) headers["X-User-Id"] = String(currentUserId);
  const response = await fetch(`/api${path}`, { ...init, headers: { ...headers, ...(init?.headers ?? {}) } });
  if (!response.ok) {
    let message = `${response.status} ${response.statusText}`;
    try {
      const body = await response.json();
      if (typeof body.detail === "string") message = body.detail;
      else if (Array.isArray(body.detail)) message = body.detail.map((d: { msg: string }) => d.msg).join("; ");
    } catch {
      /* not JSON */
    }
    throw new Error(message);
  }
  return response.status === 204 ? (undefined as T) : ((await response.json()) as T);
}

export function post<T>(path: string, body?: unknown): Promise<T> {
  return api<T>(path, { method: "POST", body: body === undefined ? undefined : JSON.stringify(body) });
}
