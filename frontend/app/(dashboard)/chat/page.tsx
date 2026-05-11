"use client";

import { useState, useRef, useEffect, useCallback } from "react";
import {
  Send,
  Loader2,
  ChevronDown,
  ExternalLink,
  Bot,
  User,
  Plus,
  MessageSquare,
  Trash2,
  CheckCircle2,
  Search,
  Cpu,
  Zap,
  ThumbsUp,
  ThumbsDown,
} from "lucide-react";

import { api, apiErrorMessage } from "@/lib/api";
import { getStoredWorkspaceId } from "@/lib/auth";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { ScrollArea } from "@/components/ui/scroll-area";
import { cn } from "@/lib/utils";

// ─── Types ───────────────────────────────────────────────────────────────────

interface Citation {
  doc_id: string;
  title: string;
  source_url: string | null;
  excerpt: string;
}

interface AgentStep {
  node: string;
  label: string;
  status: "running" | "done";
}

interface Message {
  id: string;
  role: "user" | "assistant";
  content: string;
  citations?: Citation[];
  steps?: AgentStep[];
  isLoading?: boolean;
  feedbackGiven?: 1 | -1 | null;
}

interface Conversation {
  id: string;
  title: string | null;
  updated_at: string;
}

// ─── Sub-components ──────────────────────────────────────────────────────────

function StepIndicator({ steps }: { steps: AgentStep[] }) {
  const stepIcons: Record<string, React.ReactNode> = {
    rewrite_query: <Search className="h-3 w-3" />,
    retrieve: <Cpu className="h-3 w-3" />,
    generate: <Zap className="h-3 w-3" />,
    validate: <CheckCircle2 className="h-3 w-3" />,
  };

  return (
    <div className="mb-2 flex flex-wrap gap-1.5">
      {steps.map((step, i) => (
        <span
          key={i}
          className={cn(
            "inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[10px] font-medium transition-all",
            step.status === "running"
              ? "bg-primary/15 text-primary stream-pulse"
              : "bg-secondary text-muted-foreground",
          )}
        >
          {stepIcons[step.node] ?? <Bot className="h-3 w-3" />}
          {step.label}
          {step.status === "running" && <Loader2 className="h-2.5 w-2.5 animate-spin" />}
        </span>
      ))}
    </div>
  );
}

function CitationList({ citations }: { citations: Citation[] }) {
  const [open, setOpen] = useState(false);
  if (!citations.length) return null;
  return (
    <div className="mt-2">
      <button
        onClick={() => setOpen(!open)}
        className="flex items-center gap-1 text-xs text-muted-foreground hover:text-foreground transition-colors"
      >
        <ChevronDown
          className={cn("h-3 w-3 transition-transform", open && "rotate-180")}
        />
        {citations.length} source{citations.length > 1 ? "s" : ""}
      </button>
      {open && (
        <div className="mt-2 space-y-2 border-l-2 border-primary/30 pl-3">
          {citations.map((c, i) => (
            <div key={c.doc_id} className="space-y-0.5">
              <div className="flex items-center gap-1">
                <span className="text-[10px] font-bold text-primary">[{i + 1}]</span>
                {c.source_url ? (
                  <a
                    href={c.source_url}
                    target="_blank"
                    rel="noreferrer"
                    className="text-xs text-primary hover:underline flex items-center gap-0.5"
                  >
                    {c.title || "Document"} <ExternalLink className="h-2.5 w-2.5" />
                  </a>
                ) : (
                  <span className="text-xs text-muted-foreground">{c.title || "Document"}</span>
                )}
              </div>
              <p className="text-xs text-muted-foreground line-clamp-2 leading-relaxed">{c.excerpt}</p>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

function FeedbackButtons({
  messageId,
  given,
  onFeedback,
}: {
  messageId: string;
  given: 1 | -1 | null | undefined;
  onFeedback: (id: string, rating: 1 | -1) => void;
}) {
  return (
    <div className="mt-1.5 flex items-center gap-1">
      <button
        onClick={() => onFeedback(messageId, 1)}
        className={cn(
          "rounded p-1 transition-colors",
          given === 1 ? "text-green-400" : "text-muted-foreground hover:text-green-400",
        )}
        title="Helpful"
      >
        <ThumbsUp className="h-3 w-3" />
      </button>
      <button
        onClick={() => onFeedback(messageId, -1)}
        className={cn(
          "rounded p-1 transition-colors",
          given === -1 ? "text-destructive" : "text-muted-foreground hover:text-destructive",
        )}
        title="Not helpful"
      >
        <ThumbsDown className="h-3 w-3" />
      </button>
    </div>
  );
}

function MessageBubble({
  msg,
  onFeedback,
}: {
  msg: Message;
  onFeedback: (id: string, rating: 1 | -1) => void;
}) {
  const isUser = msg.role === "user";
  return (
    <div className={cn("flex gap-3", isUser ? "justify-end" : "justify-start")}>
      {!isUser && (
        <div className="shrink-0 h-7 w-7 rounded-full bg-primary/20 flex items-center justify-center mt-0.5 ring-1 ring-primary/30">
          <Bot className="h-3.5 w-3.5 text-primary" />
        </div>
      )}
      <div className={cn("max-w-[78%]", isUser && "order-first")}>
        {/* Agent steps */}
        {!isUser && msg.steps && msg.steps.length > 0 && (
          <StepIndicator steps={msg.steps} />
        )}

        <div
          className={cn(
            "rounded-2xl px-4 py-3 text-sm",
            isUser
              ? "bg-primary text-primary-foreground ml-auto rounded-tr-sm glow-primary"
              : "bg-secondary/60 rounded-tl-sm border border-border/50",
          )}
        >
          {msg.isLoading ? (
            <div className="flex items-center gap-2 text-muted-foreground">
              <div className="flex gap-1">
                <span className="typing-dot" />
                <span className="typing-dot" />
                <span className="typing-dot" />
              </div>
              <span className="text-xs">Thinking</span>
            </div>
          ) : (
            <div className="whitespace-pre-wrap leading-relaxed">{msg.content}</div>
          )}
        </div>

        {!isUser && !msg.isLoading && (
          <>
            <CitationList citations={msg.citations ?? []} />
            <FeedbackButtons
              messageId={msg.id}
              given={msg.feedbackGiven}
              onFeedback={onFeedback}
            />
          </>
        )}
      </div>

      {isUser && (
        <div className="shrink-0 h-7 w-7 rounded-full bg-secondary flex items-center justify-center mt-0.5">
          <User className="h-3.5 w-3.5 text-muted-foreground" />
        </div>
      )}
    </div>
  );
}

const SUGGESTIONS = [
  "Why did deployment PROJ-1234 fail last week?",
  "What does the authentication service do?",
  "Find all open issues related to memory leaks",
  "What changed in the API between v1 and v2?",
];

// ─── Main page ────────────────────────────────────────────────────────────────

export default function ChatPage() {
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [activeConvId, setActiveConvId] = useState<string | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [loadingConvs, setLoadingConvs] = useState(true);
  const bottomRef = useRef<HTMLDivElement>(null);

  // ── auto-scroll ────────────────────────────────────────────────────────────
  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  // ── load conversations ─────────────────────────────────────────────────────
  const loadConversations = useCallback(async () => {
    try {
      const { data } = await api.get<Conversation[]>("/api/conversations");
      setConversations(data);
    } catch { /* ignore */ } finally {
      setLoadingConvs(false);
    }
  }, []);

  useEffect(() => { loadConversations(); }, [loadConversations]);

  // ── switch conversation ────────────────────────────────────────────────────
  async function openConversation(id: string) {
    setActiveConvId(id);
    setError(null);
    try {
      const { data } = await api.get<{ messages: Message[] }>(`/api/conversations/${id}`);
      setMessages(data.messages ?? []);
    } catch { setMessages([]); }
  }

  async function newConversation() {
    setActiveConvId(null);
    setMessages([]);
    setError(null);
  }

  async function deleteConversation(id: string, e: React.MouseEvent) {
    e.stopPropagation();
    await api.delete(`/api/conversations/${id}`);
    if (activeConvId === id) newConversation();
    setConversations((prev) => prev.filter((c) => c.id !== id));
  }

  // ── feedback ───────────────────────────────────────────────────────────────
  async function submitFeedback(messageId: string, rating: 1 | -1) {
    try {
      await api.post(`/api/messages/${messageId}/feedback`, { rating });
      setMessages((prev) =>
        prev.map((m) => m.id === messageId ? { ...m, feedbackGiven: rating } : m),
      );
    } catch { /* non-critical */ }
  }

  // ── submit query via SSE ───────────────────────────────────────────────────
  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    const query = input.trim();
    if (!query || submitting) return;

    setError(null);
    setInput("");

    const userMsg: Message = { id: `user-${Date.now()}`, role: "user", content: query };
    const loadingId = `loading-${Date.now()}`;
    const loadingMsg: Message = {
      id: loadingId,
      role: "assistant",
      content: "",
      isLoading: true,
      steps: [],
    };

    setMessages((prev) => [...prev, userMsg, loadingMsg]);
    setSubmitting(true);

    const conversationHistory = messages
      .filter((m) => !m.isLoading)
      .map((m) => ({ role: m.role, content: m.content }));

    try {
      // ── Use SSE streaming endpoint ────────────────────────────────────────
      const streamBase = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
      const wsId = getStoredWorkspaceId();
      const response = await fetch(`${streamBase}/api/stream`, {
        method: "POST",
        credentials: "include",
        headers: {
          "Content-Type": "application/json",
          ...(wsId ? { "X-Workspace-Id": wsId } : {}),
        },
        body: JSON.stringify({
          query,
          conversation_id: activeConvId ?? undefined,
          conversation_history: conversationHistory,
        }),
      });

      if (!response.ok) {
        throw new Error(`HTTP ${response.status}`);
      }

      const reader = response.body!.getReader();
      const decoder = new TextDecoder();
      let buffer = "";
      let finalAnswer = "";
      let finalCitations: Citation[] = [];
      let steps: AgentStep[] = [];

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });

        const lines = buffer.split("\n");
        buffer = lines.pop() ?? "";

        for (const line of lines) {
          if (line.startsWith("event:")) continue;
          if (!line.startsWith("data:")) continue;
          const raw = line.slice(5).trim();
          if (!raw) continue;

          try {
            const event = JSON.parse(raw) as {
              event?: string;
              node?: string;
              label?: string;
              status?: string;
              answer?: string;
              citations?: Citation[];
              message?: string;
            };

            if (event.node) {
              // step event
              steps = [
                ...steps.filter((s) => s.node !== event.node),
                { node: event.node, label: event.label ?? event.node, status: (event.status ?? "running") as "running" | "done" },
              ];
              setMessages((prev) =>
                prev.map((m) => m.id === loadingId ? { ...m, steps: [...steps] } : m),
              );
            } else if (event.answer !== undefined) {
              // done event
              finalAnswer = event.answer;
              finalCitations = event.citations ?? [];
            } else if (event.message) {
              setError(event.message);
            }
          } catch { /* malformed SSE line */ }
        }
      }

      const assistantId = `asst-${Date.now()}`;
      const assistantMsg: Message = {
        id: assistantId,
        role: "assistant",
        content: finalAnswer || "I couldn't find a relevant answer.",
        citations: finalCitations,
        steps,
        feedbackGiven: null,
      };

      setMessages((prev) => [...prev.filter((m) => m.id !== loadingId), assistantMsg]);

      // ── Persist conversation ───────────────────────────────────────────────
      try {
        let convId = activeConvId;
        if (!convId) {
          const { data: conv } = await api.post<Conversation>("/api/conversations", {
            title: query.slice(0, 60),
          });
          convId = conv.id;
          setActiveConvId(convId);
          setConversations((prev) => [conv, ...prev]);
        }
        // Append user + assistant messages
        await api.post(`/api/conversations/${convId}/messages`, { role: "user", content: query });
        await api.post(`/api/conversations/${convId}/messages`, {
          role: "assistant",
          content: finalAnswer,
          sources: finalCitations,
        });
      } catch { /* non-critical */ }

    } catch (err) {
      setError(apiErrorMessage(err, "Query failed"));
      setMessages((prev) => prev.filter((m) => m.id !== loadingId));
    } finally {
      setSubmitting(false);
    }
  }

  // ─── Render ──────────────────────────────────────────────────────────────
  return (
    <div className="flex h-full">
      {/* ── Conversation list panel ── */}
      <aside
        className="flex w-64 shrink-0 flex-col"
        style={{ borderRight: "1px solid hsl(var(--border))", background: "hsl(var(--card))" }}
      >
        <div className="flex items-center justify-between px-3 py-3" style={{ borderBottom: "1px solid hsl(var(--border))" }}>
          <span className="text-xs font-semibold uppercase tracking-widest text-muted-foreground">
            Conversations
          </span>
          <button
            onClick={newConversation}
            title="New chat"
            className="rounded-md p-1.5 text-muted-foreground hover:bg-secondary hover:text-foreground transition-colors"
          >
            <Plus className="h-3.5 w-3.5" />
          </button>
        </div>

        <ScrollArea className="flex-1">
          {loadingConvs ? (
            <div className="flex justify-center py-8">
              <Loader2 className="h-4 w-4 animate-spin text-muted-foreground" />
            </div>
          ) : conversations.length === 0 ? (
            <p className="p-4 text-center text-xs text-muted-foreground">No conversations yet.</p>
          ) : (
            <div className="space-y-0.5 p-2">
              {conversations.map((c) => (
                <button
                  key={c.id}
                  onClick={() => openConversation(c.id)}
                  className={cn(
                    "group w-full flex items-start gap-2 rounded-lg px-3 py-2 text-left text-xs transition-colors",
                    activeConvId === c.id
                      ? "bg-primary/15 text-foreground"
                      : "text-muted-foreground hover:bg-secondary/60 hover:text-foreground",
                  )}
                >
                  <MessageSquare className="h-3.5 w-3.5 mt-0.5 shrink-0" />
                  <span className="flex-1 truncate leading-relaxed">
                    {c.title ?? "Untitled chat"}
                  </span>
                  <button
                    onClick={(e) => deleteConversation(c.id, e)}
                    className="hidden group-hover:flex items-center rounded p-0.5 text-muted-foreground hover:text-destructive"
                  >
                    <Trash2 className="h-3 w-3" />
                  </button>
                </button>
              ))}
            </div>
          )}
        </ScrollArea>
      </aside>

      {/* ── Chat panel ── */}
      <div className="flex flex-1 flex-col overflow-hidden">
        {/* Messages */}
        <ScrollArea className="flex-1 px-6 py-6">
          <div className="mx-auto max-w-3xl space-y-6">
            {messages.length === 0 && (
              <div className="flex flex-col items-center justify-center py-20 text-center">
                <div className="mb-4 flex h-16 w-16 items-center justify-center rounded-2xl bg-primary/15 ring-1 ring-primary/30">
                  <Bot className="h-8 w-8 text-primary" />
                </div>
                <h2 className="text-xl font-semibold gradient-text">Ask RootScope anything</h2>
                <p className="mt-2 max-w-sm text-sm text-muted-foreground leading-relaxed">
                  Search across Jira, Confluence, and GitLab. Get grounded answers with source citations.
                </p>
                <div className="mt-6 grid grid-cols-1 gap-2 sm:grid-cols-2 text-left w-full max-w-lg">
                  {SUGGESTIONS.map((q) => (
                    <button
                      key={q}
                      onClick={() => setInput(q)}
                      className="rounded-xl border border-border bg-card/60 p-3 text-xs text-left text-muted-foreground hover:bg-secondary/60 hover:text-foreground hover:border-primary/40 transition-all"
                    >
                      {q}
                    </button>
                  ))}
                </div>
              </div>
            )}
            {messages.map((msg) => (
              <MessageBubble key={msg.id} msg={msg} onFeedback={submitFeedback} />
            ))}
            <div ref={bottomRef} />
          </div>
        </ScrollArea>

        {/* Input bar */}
        <div
          className="px-6 py-4"
          style={{ borderTop: "1px solid hsl(var(--border))", background: "hsl(var(--background))" }}
        >
          <div className="mx-auto max-w-3xl">
            {error && (
              <p className="mb-2 text-sm text-destructive">{error}</p>
            )}
            <form onSubmit={onSubmit} className="flex gap-2">
              <Input
                value={input}
                onChange={(e) => setInput(e.target.value)}
                placeholder="Ask about an incident, ticket, or system behaviour…"
                disabled={submitting}
                className="flex-1 h-11 bg-secondary/40 border-border focus-visible:ring-primary/50"
                autoFocus
              />
              <Button
                type="submit"
                disabled={submitting || !input.trim()}
                className="h-11 px-4 bg-primary hover:bg-primary/90"
              >
                {submitting ? (
                  <Loader2 className="h-4 w-4 animate-spin" />
                ) : (
                  <Send className="h-4 w-4" />
                )}
              </Button>
            </form>
            <p className="mt-2 text-center text-[11px] text-muted-foreground">
              Answers grounded in indexed documents · Always verify critical decisions
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}
