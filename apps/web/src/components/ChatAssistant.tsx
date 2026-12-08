"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";

import { api } from "@/lib/api";
import type { Chat } from "@/lib/types";

import { Markdown } from "./Markdown";
import { useProject } from "./ProjectContext";

const IDEAS = ["Something is not working as expected", "A button or screen looks wrong", "How does this application work?"];

/** The project assistant: describe a problem in plain words, it checks the app and asks the team to fix it. */
export function ChatAssistant() {
  const { project, refresh } = useProject();
  const [open, setOpen] = useState(false);
  const [chat, setChat] = useState<Chat>({ entries: [], busy: false });
  const [text, setText] = useState("");
  const [error, setError] = useState<string | null>(null);
  const bottom = useRef<HTMLDivElement>(null);
  const wasBusy = useRef(false);
  const projectId = project?.id;

  const load = useCallback(async () => {
    if (!projectId) return;
    try {
      setChat(await api.get<Chat>(`/api/projects/${projectId}/chat`));
    } catch {
      /* the next poll will try again */
    }
  }, [projectId]);

  useEffect(() => {
    if (!open) return;
    void load();
    const timer = setInterval(() => void load(), chat.busy ? 1200 : 5000);
    return () => clearInterval(timer);
  }, [open, load, chat.busy]);

  useEffect(() => {
    if (wasBusy.current && !chat.busy) void refresh(); // a change may have been opened: update state and header
    wasBusy.current = chat.busy;
  }, [chat.busy, refresh]);

  useEffect(() => {
    bottom.current?.scrollIntoView({ block: "end" });
  }, [chat.entries.length, chat.busy, open]);

  async function send(message: string) {
    const clean = message.trim();
    if (!clean || chat.busy || !projectId) return;
    setError(null);
    setText("");
    try {
      setChat(await api.post<Chat>(`/api/projects/${projectId}/chat`, { message: clean }));
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
      setText(clean);
    }
  }

  if (!project) return null;
  return (
    <>
      {!open && (
        <button className="chat-fab" onClick={() => setOpen(true)} aria-label="Open the assistant">
          <span aria-hidden>💬</span> Ask the assistant
        </button>
      )}
      {open && (
        <aside className="chat-panel" aria-label="Project assistant">
          <header>
            <div><strong>Project assistant</strong><small>Describe a problem and the team fixes the app</small></div>
            <button className="link" onClick={() => setOpen(false)} aria-label="Close the assistant">✕</button>
          </header>
          <div className="chat-body">
            {!chat.entries.length && (
              <div className="chat-empty">
                <p>Hi! Tell me what is wrong or what you would like to change. I will look at the application, ask if I need
                  to, and open a fix for the engineers. They fix the code, re-run every test and release a new version.</p>
                {IDEAS.map((idea) => <button key={idea} className="chip-button" onClick={() => void send(idea)}>{idea}</button>)}
              </div>
            )}
            {chat.entries.map((e) => e.role === "step" ? (
              <div key={e.id} className="chat-step">{e.content}…</div>
            ) : (
              <div key={e.id} className={`chat-msg ${e.role}`}>
                <small>{e.role === "user" ? e.author : "Assistant"}</small>
                <div className="bubble">{e.role === "assistant" ? <Markdown source={e.content} /> : e.content}</div>
                {e.ticket && (
                  <Link className="chat-ticket" href={`/projects/${project.id}/tickets/${e.ticket.key}`}>
                    <b>{e.ticket.key}</b> {e.ticket.title}
                    <span className={`ticket-state s-${e.ticket.status}`}>{e.ticket.status.replaceAll("_", " ")}</span>
                  </Link>
                )}
              </div>
            ))}
            {chat.busy && <div className="chat-step typing">The assistant is working…</div>}
            <div ref={bottom} />
          </div>
          {error && <div className="chat-error">{error}</div>}
          <form onSubmit={(e) => { e.preventDefault(); void send(text); }}>
            <textarea value={text} rows={2} maxLength={2000} placeholder="Describe the problem…" disabled={chat.busy}
              onChange={(e) => setText(e.target.value)}
              onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); void send(text); } }} />
            <button type="submit" disabled={chat.busy || !text.trim()}>Send</button>
          </form>
        </aside>
      )}
    </>
  );
}
