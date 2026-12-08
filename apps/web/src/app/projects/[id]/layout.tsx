"use client";

import { useParams } from "next/navigation";
import type { ReactNode } from "react";

import { ChatAssistant } from "@/components/ChatAssistant";
import { ProjectProvider } from "@/components/ProjectContext";
import { ProjectNav } from "@/components/ProjectNav";
import { ProjectHeader } from "@/components/ProjectHeader";
import { StatusBar } from "@/components/StatusBar";

export default function ProjectLayout({ children }: { children: ReactNode }) {
  const { id } = useParams<{ id: string }>();
  return (
    <ProjectProvider projectId={id}>
      <ProjectHeader />
      <div className="workspace">
        <ProjectNav />
        <div className="workspace-main">{children}</div>
      </div>
      <StatusBar />
      <ChatAssistant />
    </ProjectProvider>
  );
}
