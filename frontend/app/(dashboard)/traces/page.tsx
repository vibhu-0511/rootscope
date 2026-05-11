"use client";

import { useEffect, useState } from "react";
import {
  CheckCircle2,
  ChevronDown,
  Clock,
  Cpu,
  Loader2,
  Search,
  Zap,
  Bot,
  AlertCircle,
} from "lucide-react";

import { api } from "@/lib/api";
import { Badge } from "@/components/ui/badge";
import { ScrollArea } from "@/components/ui/scroll-area";
import { cn } from "@/lib/utils";

interface TraceRecord {
  id: string;
  query: string;
  answer: string | null;
  latency_ms: number | null;
  llm_tokens_in: number | null;
  llm_tokens_out: number | null;
  llm_tokens_cached: number | null;
  citation_count: number | null;
  faithfulness_score: number | null;
  cache_hit: boolean | null;
  created_at: string;
  langfuse_trace_id: string | null;
}

function ms(val: number | null): string {
  if (val === null) return "—";
  if (val < 1000) return `${val}ms`;
  return `${(val / 1000).toFixed(1)}s`;
}

function num(val: number | null, decimals = 0): string {
  if (val === null) return "—";
  return val.toFixed(decimals);
}

function NodeIcon({ node }: { node: string }) {
  const icons: Record<string, React.ReactNode> = {
    rewrite_query: <Search className="h-3.5 w-3.5" />,
    retrieve: <Cpu className="h-3.5 w-3.5" />,
    generate: <Zap className="h-3.5 w-3.5" />,
    validate: <CheckCircle2 className="h-3.5 w-3.5" />,
  };
  return <>{icons[node] ?? <Bot className="h-3.5 w-3.5" />}</>;
}

const PIPELINE_NODES = [
  { key: "rewrite_query", label: "Query expansion" },
  { key: "retrieve", label: "Hybrid retrieval" },
  { key: "generate", label: "LLM generation" },
  { key: "validate", label: "Citation check" },
];

function TraceRow({ trace }: { trace: TraceRecord }) {
  const [open, setOpen] = useState(false);

  const faithfulness = trace.faithfulness_score;
  const faithColor =
    faithfulness === null ? "outline" :
    faithfulness >= 0.8 ? "success" :
    faithfulness >= 0.5 ? "warning" : "destructive";

  return (
    <div className="rounded-xl border border-border bg-card/60 overflow-hidden transition-all">
      {/* Summary row */}
      <button
        onClick={() => setOpen(!open)}
        className="w-full flex items-start gap-4 px-4 py-3 text-left hover:bg-secondary/30 transition-colors"
      >
        {/* Status dot */}
        <span className="mt-1 h-2 w-2 rounded-full bg-primary shrink-0" />

        {/* Query */}
        <div className="flex-1 min-w-0">
          <p className="text-sm font-medium truncate text-foreground">{trace.query}</p>
          <p className="text-xs text-muted-foreground mt-0.5">
            {new Date(trace.created_at).toLocaleString()}
          </p>
        </div>

        {/* Metrics */}
        <div className="hidden sm:flex items-center gap-4 shrink-0 text-right">
          <div>
            <p className="text-xs font-mono text-foreground">{ms(trace.latency_ms)}</p>
            <p className="text-[10px] text-muted-foreground">latency</p>
          </div>
          <div>
            <p className="text-xs font-mono text-foreground">
              {num((trace.llm_tokens_in ?? 0) + (trace.llm_tokens_out ?? 0))}
            </p>
            <p className="text-[10px] text-muted-foreground">tokens</p>
          </div>
          <div>
            {trace.cache_hit ? (
              <Badge variant="success" className="text-[10px] py-0">cache hit</Badge>
            ) : (
              <Badge variant="outline" className="text-[10px] py-0">cache miss</Badge>
            )}
          </div>
          {faithfulness !== null && (
            <Badge variant={faithColor} className="text-[10px] py-0">
              F={num(faithfulness, 2)}
            </Badge>
          )}
        </div>

        <ChevronDown
          className={cn("h-4 w-4 text-muted-foreground shrink-0 transition-transform", open && "rotate-180")}
        />
      </button>

      {/* Expanded detail */}
      {open && (
        <div className="border-t border-border px-4 py-4 space-y-4 bg-secondary/20">
          {/* Pipeline timeline */}
          <div>
            <p className="text-[10px] font-semibold uppercase tracking-widest text-muted-foreground mb-2">
              Pipeline
            </p>
            <div className="flex items-center gap-0">
              {PIPELINE_NODES.map((node, i) => (
                <div key={node.key} className="flex items-center gap-0">
                  <div className="flex items-center gap-1.5 rounded-lg bg-primary/10 border border-primary/25 px-2.5 py-1.5">
                    <NodeIcon node={node.key} />
                    <span className="text-[10px] font-medium text-primary">{node.label}</span>
                  </div>
                  {i < PIPELINE_NODES.length - 1 && (
                    <div className="h-px w-4 bg-border" />
                  )}
                </div>
              ))}
            </div>
          </div>

          {/* Token breakdown */}
          <div>
            <p className="text-[10px] font-semibold uppercase tracking-widest text-muted-foreground mb-2">
              Tokens
            </p>
            <div className="grid grid-cols-4 gap-3">
              {[
                { label: "Input", value: num(trace.llm_tokens_in) },
                { label: "Output", value: num(trace.llm_tokens_out) },
                { label: "Cached", value: num(trace.llm_tokens_cached) },
                { label: "Citations", value: num(trace.citation_count) },
              ].map(({ label, value }) => (
                <div key={label} className="rounded-lg bg-card border border-border px-3 py-2">
                  <p className="text-xs font-mono font-semibold text-foreground">{value}</p>
                  <p className="text-[10px] text-muted-foreground">{label}</p>
                </div>
              ))}
            </div>
          </div>

          {/* Answer preview */}
          {trace.answer && (
            <div>
              <p className="text-[10px] font-semibold uppercase tracking-widest text-muted-foreground mb-2">
                Answer
              </p>
              <p className="text-xs text-muted-foreground leading-relaxed line-clamp-4">
                {trace.answer}
              </p>
            </div>
          )}

          {/* Langfuse link */}
          {trace.langfuse_trace_id && (
            <div>
              <a
                href={`https://cloud.langfuse.com/trace/${trace.langfuse_trace_id}`}
                target="_blank"
                rel="noreferrer"
                className="text-xs text-primary hover:underline"
              >
                View in Langfuse →
              </a>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

export default function TracesPage() {
  const [traces, setTraces] = useState<TraceRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [page, setPage] = useState(0);
  const PAGE_SIZE = 20;

  useEffect(() => {
    (async () => {
      try {
        const { data } = await api.get<TraceRecord[]>(
          `/api/traces?limit=${PAGE_SIZE}&offset=${page * PAGE_SIZE}`,
        );
        setTraces((prev) => (page === 0 ? data : [...prev, ...data]));
      } catch { /* ignore */ } finally {
        setLoading(false);
      }
    })();
  }, [page]);

  return (
    <div className="flex h-full flex-col">
      {/* Header */}
      <div className="px-6 py-5" style={{ borderBottom: "1px solid hsl(var(--border))" }}>
        <h1 className="text-xl font-semibold">Agent Traces</h1>
        <p className="mt-1 text-sm text-muted-foreground">
          Every query run logged with latency, tokens, cache status, and faithfulness score.
        </p>
      </div>

      {loading && traces.length === 0 ? (
        <div className="flex flex-1 items-center justify-center">
          <Loader2 className="h-5 w-5 animate-spin text-muted-foreground" />
        </div>
      ) : traces.length === 0 ? (
        <div className="flex flex-1 flex-col items-center justify-center gap-3 text-center">
          <div className="flex h-14 w-14 items-center justify-center rounded-2xl bg-muted">
            <AlertCircle className="h-7 w-7 text-muted-foreground" />
          </div>
          <p className="text-sm font-medium">No traces yet</p>
          <p className="max-w-xs text-xs text-muted-foreground">
            Run a query in the Chat tab and traces will appear here automatically.
          </p>
        </div>
      ) : (
        <ScrollArea className="flex-1">
          <div className="mx-auto max-w-4xl space-y-3 p-6">
            {/* Summary bar */}
            <div className="mb-4 flex items-center gap-6 rounded-xl border border-border bg-card/60 px-4 py-3">
              <div>
                <p className="text-lg font-semibold text-foreground">{traces.length}</p>
                <p className="text-xs text-muted-foreground">total queries</p>
              </div>
              <div>
                <p className="text-lg font-semibold text-foreground">
                  {ms(
                    Math.round(
                      traces.reduce((sum, t) => sum + (t.latency_ms ?? 0), 0) / traces.length,
                    ),
                  )}
                </p>
                <p className="text-xs text-muted-foreground">avg latency</p>
              </div>
              <div>
                <p className="text-lg font-semibold text-green-400">
                  {traces.filter((t) => t.cache_hit).length}
                </p>
                <p className="text-xs text-muted-foreground">cache hits</p>
              </div>
              <div>
                <p className="text-lg font-semibold text-foreground">
                  {num(
                    traces.reduce((sum, t) => sum + (t.faithfulness_score ?? 0), 0) /
                      Math.max(1, traces.filter((t) => t.faithfulness_score !== null).length),
                    2,
                  )}
                </p>
                <p className="text-xs text-muted-foreground">avg faithfulness</p>
              </div>
            </div>

            {traces.map((t) => <TraceRow key={t.id} trace={t} />)}

            {/* Load more */}
            <div className="flex justify-center pt-2">
              <Button
                variant="outline"
                size="sm"
                onClick={() => setPage((p) => p + 1)}
                disabled={loading}
                className="text-xs"
              >
                {loading ? <Loader2 className="mr-2 h-3 w-3 animate-spin" /> : null}
                Load more
              </Button>
            </div>
          </div>
        </ScrollArea>
      )}
    </div>
  );
}

// ── local Button alias so this file is self-contained ─────────────────────
function Button({
  children,
  onClick,
  disabled,
  size,
  variant,
  className,
}: {
  children: React.ReactNode;
  onClick?: () => void;
  disabled?: boolean;
  size?: string;
  variant?: string;
  className?: string;
}) {
  return (
    <button
      onClick={onClick}
      disabled={disabled}
      className={cn(
        "inline-flex items-center justify-center rounded-lg border border-border px-3 py-1.5 text-sm text-muted-foreground hover:bg-secondary hover:text-foreground transition-colors disabled:opacity-50",
        className,
      )}
    >
      {children}
    </button>
  );
}
