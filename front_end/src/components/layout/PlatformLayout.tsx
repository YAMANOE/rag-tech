"use client";

/**
 * PlatformLayout.tsx
 * ─────────────────────────────────────────────────────────────────────────────
 * Shell layout used by all protected platform pages.
 * Composes Sidebar + Navbar and manages the sidebar collapsed state.
 * ─────────────────────────────────────────────────────────────────────────────
 */

import { useState } from "react";
import Sidebar from "./Sidebar";
import Navbar  from "./Navbar";
import { useAuth } from "@/contexts/AuthContext";
import { cn } from "@/lib/utils";

export default function PlatformLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const { user } = useAuth();
  const isRtl = user?.preferredLang === "ar";

  return (
    <div
      className={cn("flex h-screen overflow-hidden bg-surface-muted", isRtl && "font-arabic")}
      dir={isRtl ? "rtl" : "ltr"}
    >
      {/* Sidebar */}
      <Sidebar
        isCollapsed={sidebarCollapsed}
        onToggle={() => setSidebarCollapsed((v) => !v)}
      />

      {/* Main area */}
      <div className="flex flex-1 flex-col overflow-hidden">
        <Navbar />
        <main
          id="main-content"
          className="tatreez-bg flex-1 overflow-y-auto p-6"
          role="main"
        >
          {children}
        </main>
      </div>
    </div>
  );
}
