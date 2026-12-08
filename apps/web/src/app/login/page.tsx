"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { ErrorBox } from "@/components/Common";
import { api, setToken } from "@/lib/api";
import { forgetProject } from "@/lib/lastProject";

/** Simple sign-in. The demo account is prefilled: demo@ey.com / demo. */
export default function LoginPage() {
  const router = useRouter();
  const [email, setEmail] = useState("demo@ey.com");
  const [password, setPassword] = useState("demo");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function signIn(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const { access_token } = await api.post<{ access_token: string }>("/api/auth/login", { email, password });
      setToken(access_token);
      forgetProject(); // a fresh sign-in starts clean: no "back to" link
      router.push("/projects");
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
      setBusy(false);
    }
  }

  return (
    <div className="narrow login">
      <h1>Sign in</h1>
      <p className="muted">Demo account: <b>demo@ey.com</b> with password <b>demo</b>.</p>
      <ErrorBox error={error} />
      <form className="card login-form" onSubmit={signIn}>
        <label>Email
          <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="username" required />
        </label>
        <label>Password
          <input type="password" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="current-password" required />
        </label>
        <button type="submit" disabled={busy}>{busy ? "Signing in…" : "Sign in"}</button>
      </form>
    </div>
  );
}
