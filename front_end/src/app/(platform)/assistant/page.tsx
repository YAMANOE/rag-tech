"use client";

import { useState, useRef, useEffect, useId, useCallback, useMemo } from "react";
import { Send, Bot, User, Loader2, Plus, MessageSquare, Trash2 } from "lucide-react";
import ReactMarkdown from "react-markdown";

import ProtectedRoute from "@/components/auth/ProtectedRoute";
import { useAuth } from "@/contexts/AuthContext";
import { cn } from "@/lib/utils";
import { api } from "@/lib/api";
import LegislationViewer, { type LegislationInfo } from "@/components/ui/LegislationViewer";
import type { ChatMessage, ReferenceDoc } from "@/types/api";

type SessionRow = {
  id: string;
  title: string;
  messageCount: number;
  lastActivityAt: string;
};

const NEW_CHAT_WELCOME: Record<"ar" | "en", string> = {
  ar: "محادثة جديدة: كيف يمكنني مساعدتك في تحليل التشريعات الأردنية اليوم؟",
  en: "New conversation: How can I assist you with Jordanian legislation today?",
};

function preprocessCitations(content: string): string {
  return content.replace(
    /المادة\s+(\d+)\s+من\s+((قانون|نظام|لائحة|تعليمات)\s+(?:[\u0600-\u06FF]+(?:\s+[\u0600-\u06FF]+){0,4}))/g,
    (match, num: string, fullLawName: string) =>
      `[📄 ${match}](citation://${encodeURIComponent(num)}/${encodeURIComponent(fullLawName.trim())})`,
  );
}

export default function AssistantPage() {
  const { user } = useAuth();
  const isRtl = user?.preferredLang === "ar";
  const lang = isRtl ? "ar" : "en";
  const inputId = useId();

  const [selectedLegislation, setSelectedLegislation] = useState<LegislationInfo | null>(null);
  const [panelOpen, setPanelOpen] = useState(false);
  const closeTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  const openViewer = useCallback((info: LegislationInfo) => {
    if (closeTimerRef.current) clearTimeout(closeTimerRef.current);
    setSelectedLegislation(info);
    setPanelOpen(true);
  }, []);

  const closeViewer = useCallback(() => {
    setPanelOpen(false);
    closeTimerRef.current = setTimeout(() => setSelectedLegislation(null), 320);
  }, []);

  useEffect(() => {
    return () => {
      if (closeTimerRef.current) clearTimeout(closeTimerRef.current);
    };
  }, []);

  const [sessions, setSessions] = useState<SessionRow[]>([]);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [bootLoading, setBootLoading] = useState(true);
  const [activeSessionId, setActiveSessionId] = useState<string | null>(null);
  const bottomRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);

  const loadSessions = useCallback(async () => {
    const { data } = await api.assistant.sessions();
    const normalized: SessionRow[] = (data.sessions ?? []).map((session: {
      id: string;
      title: string | null;
      messageCount: number;
      lastActivityAt: string;
    }) => ({
      id: session.id,
      title: session.title || (isRtl ? "محادثة جديدة" : "New conversation"),
      messageCount: session.messageCount,
      lastActivityAt: session.lastActivityAt,
    }));

    setSessions(normalized);
    return normalized;
  }, [isRtl]);

  const loadMessages = useCallback(async (sessionId: string) => {
    const { data } = await api.assistant.history(sessionId);
    const loadedMessages = (data.messages ?? []) as ChatMessage[];
    setMessages(loadedMessages);
  }, []);

  const createSession = useCallback(async () => {
    const { data } = await api.assistant.createSession();

    const sessionId = data.sessionId as string;
    setActiveSessionId(sessionId);
    setMessages([
      {
        id: `welcome-${Date.now()}`,
        role: "assistant",
        content: NEW_CHAT_WELCOME[lang],
        timestamp: new Date().toISOString(),
      },
    ]);

    await loadSessions();
    return sessionId;
  }, [lang, loadSessions]);

  useEffect(() => {
    const bootstrap = async () => {
      try {
        const loadedSessions = await loadSessions();
        if (!loadedSessions.length) {
          setMessages([
            {
              id: "welcome-empty",
              role: "assistant",
              content: NEW_CHAT_WELCOME[lang],
              timestamp: new Date().toISOString(),
            },
          ]);
          return;
        }

        const first = loadedSessions[0];
        setActiveSessionId(first.id);
        await loadMessages(first.id);
      } finally {
        setBootLoading(false);
      }
    };

    bootstrap();
  }, [lang, loadMessages, loadSessions]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  const handleSend = async () => {
    const text = input.trim();
    if (!text || loading) return;

    const optimisticUserMessage: ChatMessage = {
      id: `pending-user-${Date.now()}`,
      role: "user",
      content: text,
      timestamp: new Date().toISOString(),
    };

    setInput("");
    setLoading(true);
    setMessages((prev) => [...prev, optimisticUserMessage]);

    try {
      let sessionId = activeSessionId;
      if (!sessionId) {
        sessionId = await createSession();
      }

      const { data } = await api.assistant.chat({ sessionId, message: text });
      const userMessage = data.userMessage as ChatMessage;
      const assistantMessage = data.assistantMessage as ChatMessage;

      setMessages((prev) => {
        const withoutOptimistic = prev.filter((msg) => msg.id !== optimisticUserMessage.id);
        return [...withoutOptimistic, userMessage, assistantMessage];
      });
      await loadSessions();
    } catch {
      setMessages((prev) => prev.filter((msg) => msg.id !== optimisticUserMessage.id));
    } finally {
      setLoading(false);
      inputRef.current?.focus();
    }
  };

  const handleSelectSession = async (sessionId: string) => {
    setActiveSessionId(sessionId);
    await loadMessages(sessionId);
  };

  const handleNewSession = async () => {
    await createSession();
  };

  const handleDeleteSession = async (sessionId: string) => {
    const confirmed = window.confirm(
      isRtl
        ? "هل تريد حذف هذه المحادثة نهائياً؟"
        : "Do you want to permanently delete this conversation?",
    );

    if (!confirmed) return;

    await api.assistant.deleteSession(sessionId);

    if (activeSessionId === sessionId) {
      setActiveSessionId(null);
      setMessages([
        {
          id: `welcome-${Date.now()}`,
          role: "assistant",
          content: NEW_CHAT_WELCOME[lang],
          timestamp: new Date().toISOString(),
        },
      ]);
    }

    const updatedSessions = await loadSessions();

    if (activeSessionId === sessionId && updatedSessions.length > 0) {
      const nextSession = updatedSessions[0];
      setActiveSessionId(nextSession.id);
      await loadMessages(nextSession.id);
    }
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSend();
    }
  };

  const groupedSessions = useMemo(() => {
    const now = new Date();
    const todayKey = now.toDateString();
    const yesterday = new Date(now);
    yesterday.setDate(now.getDate() - 1);
    const yesterdayKey = yesterday.toDateString();

    const groups: Array<{ labelAr: string; labelEn: string; sessions: SessionRow[] }> = [
      { labelAr: "اليوم", labelEn: "Today", sessions: [] },
      { labelAr: "أمس", labelEn: "Yesterday", sessions: [] },
      { labelAr: "أقدم", labelEn: "Older", sessions: [] },
    ];

    sessions.forEach((session) => {
      const activity = new Date(session.lastActivityAt).toDateString();
      if (activity === todayKey) groups[0].sessions.push(session);
      else if (activity === yesterdayKey) groups[1].sessions.push(session);
      else groups[2].sessions.push(session);
    });

    return groups.filter((group) => group.sessions.length > 0);
  }, [sessions]);

  if (bootLoading) {
    return (
      <ProtectedRoute requiredPermissions={["assistant.use"]}>
        <div className="flex h-[calc(100vh-4rem-3rem)] items-center justify-center rounded-xl border border-border bg-surface shadow-card">
          <Loader2 className="h-8 w-8 animate-spin text-brand-700" />
        </div>
      </ProtectedRoute>
    );
  }

  return (
    <ProtectedRoute requiredPermissions={["assistant.use"]}>
      <div className="flex h-[calc(100vh-4rem-3rem)] gap-4 overflow-hidden">
        <ChatHistorySidebar
          activeId={activeSessionId}
          groups={groupedSessions}
          onSelect={handleSelectSession}
          onDelete={handleDeleteSession}
          onNew={handleNewSession}
          isRtl={isRtl}
        />

        <div className="flex flex-1 flex-col overflow-hidden rounded-xl border border-border bg-surface shadow-card">
          <div className="flex items-center gap-3 border-b border-border px-5 py-4">
            <div className="flex h-9 w-9 items-center justify-center rounded-full bg-brand-100">
              <Bot className="h-5 w-5 text-brand-700" />
            </div>
            <div>
              <p className="text-sm font-semibold text-slate-800">
                {isRtl ? "المساعد القانوني الذكي | AI Legal Assistant" : "AI Legal Assistant | المساعد القانوني الذكي"}
              </p>
              <p className="text-xs text-slate-500">
                {isRtl ? "سجل المحادثة محفوظ تلقائيًا" : "Chat history is persisted automatically"}
              </p>
            </div>
            <span className="ms-auto flex items-center gap-1 rounded-full bg-emerald-50 px-2.5 py-0.5 text-xs font-medium text-emerald-700">
              <span className="h-1.5 w-1.5 rounded-full bg-emerald-500" />
              Online
            </span>
          </div>

          <div className="flex-1 overflow-y-auto space-y-4 px-5 py-4">
            {messages.map((msg) => (
              <MessageBubble
                key={msg.id}
                msg={msg}
                isRtl={isRtl}
                onCitationClick={openViewer}
                onResourceClick={openViewer}
              />
            ))}
            {loading && <TypingIndicator />}
            <div ref={bottomRef} />
          </div>

          <div className="border-t border-border px-4 py-3">
            <div className="flex items-end gap-2 rounded-xl border border-border bg-surface-muted p-2 focus-within:border-brand-400 focus-within:ring-2 focus-within:ring-brand-100 transition">
              <label htmlFor={inputId} className="sr-only">
                {isRtl ? "اكتب سؤالك" : "Type your question"}
              </label>
              <textarea
                id={inputId}
                ref={inputRef}
                rows={1}
                value={input}
                onChange={(e) => setInput(e.target.value)}
                onKeyDown={handleKeyDown}
                placeholder={isRtl ? "اسأل عن أي تشريع أو تعارض قانوني…" : "Ask about any law, conflict, or legal interpretation…"}
                className="flex-1 resize-none bg-transparent text-sm text-slate-900 placeholder:text-slate-400 focus:outline-none"
                style={{ maxHeight: "8rem", overflowY: "auto" }}
              />
              <button
                onClick={handleSend}
                disabled={!input.trim() || loading}
                aria-label={isRtl ? "إرسال" : "Send"}
                className={cn(
                  "flex h-8 w-8 shrink-0 items-center justify-center rounded-lg transition-colors",
                  input.trim() && !loading
                    ? "bg-brand-700 text-white hover:bg-brand-800"
                    : "bg-slate-200 text-slate-400 cursor-not-allowed",
                )}
              >
                {loading ? <Loader2 className="h-4 w-4 animate-spin" /> : <Send className="h-4 w-4" />}
              </button>
            </div>
            <p className="mt-1.5 px-1 text-[10px] text-slate-400">
              {isRtl ? "اضغط Enter للإرسال • Shift+Enter لسطر جديد" : "Press Enter to send · Shift+Enter for new line"}
            </p>
          </div>
        </div>

        <div
          className="hidden shrink-0 xl:block"
          style={{
            width: panelOpen ? "22rem" : 0,
            opacity: panelOpen ? 1 : 0,
            overflow: "hidden",
            transition: "width 300ms cubic-bezier(0.4,0,0.2,1), opacity 250ms ease",
            minWidth: 0,
          }}
          aria-hidden={!panelOpen}
        >
          {selectedLegislation && (
            <div className="h-full w-[22rem]">
              <LegislationViewer
                legislation={selectedLegislation}
                onClose={closeViewer}
                isRtl={isRtl}
              />
            </div>
          )}
        </div>
      </div>
    </ProtectedRoute>
  );
}

function MessageBubble({
  msg,
  isRtl,
  onCitationClick,
  onResourceClick,
}: {
  msg: ChatMessage;
  isRtl: boolean;
  onCitationClick: (info: LegislationInfo) => void;
  onResourceClick: (info: LegislationInfo) => void;
}) {
  const isUser = msg.role === "user";
  const contentToRender = !isUser ? preprocessCitations(msg.content) : msg.content;

  const citationLinkRenderer = ({
    href,
    children,
  }: React.AnchorHTMLAttributes<HTMLAnchorElement>) => {
    if (href?.startsWith("citation://")) {
      const [rawNum, rawLaw] = href.replace("citation://", "").split("/");
      const articleNumber = decodeURIComponent(rawNum ?? "");
      const lawName = decodeURIComponent(rawLaw ?? "");

      return (
        <button
          type="button"
          onClick={() => onCitationClick({ articleNumber, lawName })}
          title={isRtl ? "انقر لعرض المادة" : "Click to preview article"}
          className="inline-flex items-center gap-0.5 rounded bg-amber-50 px-1.5 py-0.5 text-xs font-semibold text-amber-800 underline underline-offset-2 decoration-dashed hover:bg-amber-100 transition-colors focus:outline-none focus:ring-2 focus:ring-amber-300"
          style={{ borderBottom: "1px solid #D2B48C" }}
        >
          {children}
        </button>
      );
    }

    return (
      <a
        href={href}
        target="_blank"
        rel="noopener noreferrer"
        className="underline hover:opacity-80"
      >
        {children}
      </a>
    );
  };

  return (
    <div className={cn("flex items-end gap-2", isUser && "flex-row-reverse")}>
      <div
        className={cn(
          "flex h-7 w-7 shrink-0 items-center justify-center rounded-full",
          isUser ? "bg-brand-700" : "bg-slate-200",
        )}
      >
        {isUser ? <User className="h-4 w-4 text-white" /> : <Bot className="h-4 w-4 text-slate-600" />}
      </div>

      <div
        className={cn(
          "max-w-[75%] rounded-2xl px-4 py-2.5 text-sm",
          isUser
            ? "rounded-br-sm bg-brand-700 text-white"
            : "rounded-bl-sm border border-border bg-surface text-slate-800",
        )}
      >
        <div className="prose prose-sm max-w-none prose-p:text-inherit prose-headings:text-inherit prose-strong:text-inherit prose-code:text-inherit prose-blockquote:text-slate-500">
          <ReactMarkdown
            components={{
              // eslint-disable-next-line @typescript-eslint/no-explicit-any
              a: citationLinkRenderer as any,
            }}
          >
            {contentToRender}
          </ReactMarkdown>
        </div>
        <p className={cn("mt-1 text-[10px] opacity-60", isUser ? "text-end text-blue-100" : "text-slate-400")}>
          {new Date(msg.timestamp).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}
        </p>
        {!isUser && Array.isArray(msg.references) && msg.references.length > 0 && (
          <div className="mt-2 border-t border-border/70 pt-2">
            <p className="mb-1 text-[10px] font-semibold uppercase tracking-wide text-slate-500">
              {isRtl ? "المصادر" : "Resources"}
            </p>
            <div className="flex flex-wrap gap-1.5">
              {msg.references.slice(0, 6).map((ref: ReferenceDoc) => (
                <button
                  key={ref.id}
                  type="button"
                  onClick={() =>
                    onResourceClick({
                      articleNumber: ref.sectionLabel || "",
                      lawName: ref.titleAr || ref.titleEn,
                      docSlug: ref.docSlug,
                      url: ref.url,
                      focusSectionLabel: ref.sectionLabel,
                      excerpt: ref.excerpt,
                      fromReference: true,
                    })
                  }
                  className="rounded-full border border-amber-200 bg-amber-50 px-2 py-0.5 text-[11px] font-medium text-amber-800 hover:bg-amber-100"
                  title={ref.excerpt || (isRtl ? "عرض القانون" : "View legislation")}
                >
                  {(ref.titleAr || ref.titleEn || ref.docSlug || "document").slice(0, 42)}
                </button>
              ))}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

function TypingIndicator() {
  return (
    <div className="flex items-end gap-2">
      <div className="flex h-7 w-7 items-center justify-center rounded-full bg-slate-200">
        <Bot className="h-4 w-4 text-slate-600" />
      </div>
      <div className="flex items-center gap-1 rounded-2xl rounded-bl-sm border border-border bg-surface px-4 py-3">
        {[0, 150, 300].map((delay) => (
          <span
            key={delay}
            className="h-1.5 w-1.5 rounded-full bg-slate-400 animate-bounce"
            style={{ animationDelay: `${delay}ms` }}
          />
        ))}
      </div>
    </div>
  );
}

function ChatHistorySidebar({
  activeId,
  groups,
  onSelect,
  onDelete,
  onNew,
  isRtl,
}: {
  activeId: string | null;
  groups: Array<{ labelAr: string; labelEn: string; sessions: SessionRow[] }>;
  onSelect: (id: string) => void;
  onDelete: (id: string) => void;
  onNew: () => void;
  isRtl: boolean;
}) {
  return (
    <aside className="hidden xl:flex w-64 shrink-0 flex-col overflow-hidden rounded-xl border border-border bg-surface shadow-card">
      <div className="border-b border-border px-3 py-3">
        <button
          onClick={onNew}
          className="flex w-full items-center gap-2 rounded-lg bg-brand-700 px-3 py-2 text-sm font-semibold text-white shadow-sm transition-colors hover:bg-brand-800 active:bg-brand-900"
        >
          <Plus className="h-4 w-4 shrink-0" aria-hidden="true" />
          {isRtl ? "استفسار جديد" : "New Inquiry"}
        </button>
      </div>

      <p className="select-none px-4 pb-1 pt-4 text-[10px] font-semibold uppercase tracking-widest text-slate-400">
        {isRtl ? "عمليات بحث سابقة" : "Recent Inquiries"}
      </p>

      <div className="flex-1 overflow-y-auto px-2 pb-4">
        {groups.map((group) => (
          <div key={group.labelEn} className="mt-3">
            <p className="mb-1 px-2 text-[10px] font-medium text-slate-400">
              {isRtl ? group.labelAr : group.labelEn}
            </p>
            <ul className="space-y-0.5">
              {group.sessions.map((session) => (
                <li key={session.id}>
                  <div
                    className={cn(
                      "group flex w-full items-center gap-2 rounded-lg px-3 py-2 text-start text-xs transition-colors",
                      session.id === activeId
                        ? "bg-brand-50 font-medium text-brand-800"
                        : "text-slate-600 hover:bg-surface-subtle hover:text-slate-800",
                    )}
                  >
                    <button
                      onClick={() => onSelect(session.id)}
                      className="flex min-w-0 flex-1 items-center gap-2"
                    >
                      <MessageSquare
                        className={cn(
                          "h-3.5 w-3.5 shrink-0",
                          session.id === activeId ? "text-brand-600" : "text-slate-400",
                        )}
                        aria-hidden="true"
                      />
                      <span className="line-clamp-2 leading-snug">{session.title}</span>
                    </button>

                    <button
                      type="button"
                      onClick={() => onDelete(session.id)}
                      title={isRtl ? "حذف المحادثة" : "Delete conversation"}
                      aria-label={isRtl ? "حذف المحادثة" : "Delete conversation"}
                      className="rounded p-1 text-slate-400 opacity-0 transition hover:bg-red-50 hover:text-red-600 group-hover:opacity-100"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                </li>
              ))}
            </ul>
          </div>
        ))}

        {groups.length === 0 && (
          <p className="px-3 py-4 text-xs text-slate-400">
            {isRtl ? "لا توجد محادثات بعد." : "No conversations yet."}
          </p>
        )}
      </div>
    </aside>
  );
}
