"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { api, getToken, setToken } from "@/lib/api";
import { forgetProject, lastProject, type LastProject } from "@/lib/lastProject";
import type { User } from "@/lib/types";

export function Header() {
  const [user, setUser] = useState<User | null>(null);
  const [back, setBack] = useState<LastProject | null>(null);
  const pathname = usePathname();
  const router = useRouter();

  useEffect(() => {
    if (!getToken()) {
      setUser(null);
      if (pathname !== "/login") router.replace("/login");
      return;
    }
    setBack(lastProject());
    api.get<User>("/api/auth/me").then(setUser).catch(() => setUser(null));
  }, [pathname, router]);

  return (
    <header className="topbar">
      <Link href="/projects" className="brand" aria-label="EY Digital Co-worker home">
        <span className="logo-mark" aria-hidden="true">EY</span>
        <span className="brand-text"><strong>Digital Co-worker</strong><small>From use case to working software</small></span>
      </Link>
      {pathname === "/projects" && back && (
        <Link href={`/projects/${back.id}`} className="back-link" title={back.name}>← Back to {back.key}</Link>
      )}
      <nav>
        {user && (
          <>
            <span className="muted-inverse">{user.display_name} ({user.email})</span>
            <button className="link" onClick={() => { setToken(null); forgetProject(); setBack(null); router.push("/login"); }}>Sign out</button>
          </>
        )}
      </nav>
    </header>
  );
}
