"use client";

import { useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import {
  ArrowLeft,
  Bot,
  ChevronDown,
  Download,
  ExternalLink,
  Loader2,
  Play,
  RefreshCw,
  Search,
} from "lucide-react";

import { api, apiErrorMessage } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";

// ─── Types ───────────────────────────────────────────────────────────────────

interface RunbookParam {
  name: string;
  description: string;
  default: string;
  required: boolean;
}

interface Runbook {
  id: string;
  name: string;
  description: string | null;
  query_template: string;
  parameters: RunbookParam[];
  investigation_steps: string[];
  tags: string[];
  run_count: number;
  success_count: number;
  avg_helpful_rating: number | null;
}

interface Citation {
  doc_id: string;
  title: string;
  source_url: string | null;
  excerpt: string;
}

interface ExecuteResult {
  execution_id: string;
  resolved_query: string;
  answer: string | null;
  citations: Citation[];
}

interface InvestigationStepResult {
  step: string;
  query: string;
  answer: string;
  citations: Citation[];
}

interface InvestigationResult {
  execution_id: string;
  runbook_id: string;
  steps: InvestigationStepResult[];
  report: string;
}

// ─── Citations panel ──────────────────────────────────────────────────────────

function CitationsPanel({ citations }: { citations: Citation[] }) {
  const [open, setOpen] = useState(false);
  if (!citations.length) return null;
  return (
    <div className="mt-3">
      <button
        onClick={() => setOpen(!open)}
        className="flex items-center gap-1 text-xs text-muted-foreground hover:text-foreground"
      >
        <ChevronDown className={cn("h-3 w-3 transition-transform", open && "rotate-180")} />
        {citations.length} source{citations.length > 1 ? "s" : ""}
      </button>
      {open && (
        <div className="mt-2 space-y-2 border-l-2 border-primary/30 pl-3">
          {citations.map((c, i) => (
            <div key={c.doc_id ?? i}>
              <div className="flex items-center gap-1">
                <span className="text-[10px] font-bold text-primary">[{i + 1}]</span>
                {c.source_url ? (
                  <a href={c.source_url} target="_blank" rel="noreferrer"
                    className="text-xs text-primary hover:underline flex items-center gap-0.5">
                    {c.title || "Document"} <ExternalLink className="h-2.5 w-2.5" />
                  </a>
                ) : (
                  <span className="text-xs text-muted-foreground">{c.title || "Document"}</span>
                )}
              </div>
              {c.excerpt && (
                <p className="text-xs text-muted-foreground line-clamp-2 mt-0.5">{c.excerpt}</p>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

// ─── Investigation report ─────────────────────────────────────────────────────

function InvestigationReport({ result }: { result: InvestigationResult }) {
  const [expanded, setExpanded] = useState<number | null>(null);
  return (
    <div className="rounded-xl border border-primary/30 bg-card/60 p-4 space-y-4">
      <div className="flex items-center gap-2">
        <div className="h-7 w-7 rounded-full bg-primary/20 flex items-center justify-center">
          <Search className="h-3.5 w-3.5 text-primary" />
        </div>
        <p className="text-xs font-semibold uppercase tracking-widest text-muted-foreground">
          Investigation report · {result.steps.length} steps
        </p>
      </div>

      {result.steps.map((s, i) => (
        <div key={i} className="rounded-lg border border-border bg-secondary/20 overflow-hidden">
          <button
            onClick={() => setExpanded(expanded === i ? null : i)}
            className="flex w-full items-center gap-3 px-3 py-2.5 text-left hover:bg-secondary/40 transition-colors"
          >
            <span className="flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-primary/20 text-[10px] font-bold text-primary">
              {i + 1}
            </span>
            <span className="flex-1 text-xs font-medium text-foreground truncate">{s.step}</span>
            <ChevronDown className={cn("h-3.5 w-3.5 text-muted-foreground transition-transform", expanded === i && "rotate-180")} />
          </button>
          {expanded === i && (
            <div className="border-t border-border px-3 py-3 space-y-2">
              <p className="font-mono text-[10px] text-muted-foreground/70 bg-secondary/40 rounded px-2 py-1">
                {s.query}
              </p>
              <p className="text-sm leading-relaxed text-foreground whitespace-pre-wrap">
                {s.answer}
              </p>
              <CitationsPanel citations={s.citations ?? []} />
            </div>
          )}
        </div>
      ))}
    </div>
  );
}

// ─── Main page ────────────────────────────────────────────────────────────────

export default function RunbookDetailPage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const [runbook, setRunbook] = useState<Runbook | null>(null);
  const [loading, setLoading] = useState(true);
  const [params, setParams] = useState<Record<string, string>>({});
  const [running, setRunning] = useState(false);
  const [investigating, setInvestigating] = useState(false);
  const [result, setResult] = useState<ExecuteResult | null>(null);
  const [investigationResult, setInvestigationResult] = useState<InvestigationResult | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    (async () => {
      try {
        const { data } = await api.get<Runbook>(`/api/runbooks/${id}`);
        setRunbook(data);
        const defaults: Record<string, string> = {};
        for (const p of data.parameters ?? []) {
          if (p.default) defaults[p.name] = p.default;
        }
        setParams(defaults);
      } catch { router.replace("/runbooks"); }
      finally { setLoading(false); }
    })();
  }, [id, router]);

  async function runRunbook() {
    setError(null);
    setResult(null);
    setInvestigationResult(null);
    setRunning(true);
    try {
      const { data } = await api.post<ExecuteResult>(`/api/runbooks/${id}/run`, {
        parameters: params,
      });
      setResult(data);
    } catch (err) {
      setError(apiErrorMessage(err, "Execution failed"));
    } finally { setRunning(false); }
  }

  async function runInvestigation() {
    setError(null);
    setResult(null);
    setInvestigationResult(null);
    setInvestigating(true);
    try {
      const { data } = await api.post<InvestigationResult>(
        `/api/runbooks/${id}/run/investigate`,
        { parameters: params },
      );
      setInvestigationResult(data);
    } catch (err) {
      setError(apiErrorMessage(err, "Investigation failed"));
    } finally { setInvestigating(false); }
  }

  async function exportYaml() {
    try {
      const res = await api.get(`/api/runbooks/${id}/export`, {
        responseType: "blob",
      });
      const url = URL.createObjectURL(new Blob([res.data as BlobPart]));
      const a = document.createElement("a");
      a.href = url;
      a.download = `${runbook?.name ?? "runbook"}.yaml`;
      a.click();
      URL.revokeObjectURL(url);
    } catch { /* ignore */ }
  }

  if (loading) {
    return (
      <div className="flex h-full items-center justify-center">
        <Loader2 className="h-5 w-5 animate-spin text-muted-foreground" />
      </div>
    );
  }
  if (!runbook) return null;

  const hasParams = (runbook.parameters ?? []).length > 0;
  const hasSteps = (runbook.investigation_steps ?? []).length > 0;
  const isBusy = running || investigating;

  return (
    <div className="flex h-full flex-col">
      {/* Header */}
      <div className="px-6 py-4" style={{ borderBottom: "1px solid hsl(var(--border))" }}>
        <button
          onClick={() => router.back()}
          className="mb-2 flex items-center gap-1 text-xs text-muted-foreground hover:text-foreground transition-colors"
        >
          <ArrowLeft className="h-3 w-3" /> Back to runbooks
        </button>
        <div className="flex items-start justify-between gap-4">
          <div>
            <h1 className="text-xl font-semibold">{runbook.name}</h1>
            {runbook.description && (
              <p className="mt-1 text-sm text-muted-foreground">{runbook.description}</p>
            )}
            <div className="mt-2 flex flex-wrap gap-1.5">
              {(runbook.tags ?? []).map((t) => (
                <Badge key={t} variant="secondary" className="text-[10px]">{t}</Badge>
              ))}
              <Badge variant="outline" className="text-[10px]">
                {runbook.run_count} run{runbook.run_count !== 1 ? "s" : ""}
              </Badge>
            </div>
          </div>

          {/* Action buttons */}
          <div className="flex items-center gap-2 shrink-0">
            <button
              onClick={exportYaml}
              className="flex items-center gap-1.5 rounded-lg border border-border px-3 py-1.5 text-xs text-muted-foreground hover:bg-secondary hover:text-foreground transition-colors"
            >
              <Download className="h-3.5 w-3.5" />
              Export YAML
            </button>
            {hasSteps && (
              <Button
                variant="outline"
                onClick={runInvestigation}
                disabled={isBusy}
                className="gap-1.5 text-xs"
                size="sm"
              >
                {investigating ? (
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                ) : (
                  <Search className="h-3.5 w-3.5" />
                )}
                {investigating ? "Investigating…" : "Investigate"}
              </Button>
            )}
            <Button onClick={runRunbook} disabled={isBusy} className="gap-2" size="sm">
              {running ? <Loader2 className="h-4 w-4 animate-spin" /> : <Play className="h-4 w-4" />}
              {running ? "Running…" : "Run"}
            </Button>
          </div>
        </div>
      </div>

      <div className="flex-1 overflow-y-auto p-6">
        <div className="mx-auto max-w-3xl space-y-6">
          {/* Query template */}
          <div className="rounded-xl border border-border bg-card/60 p-4 space-y-2">
            <p className="text-xs font-semibold uppercase tracking-widest text-muted-foreground">
              Query template
            </p>
            <pre className="font-mono text-sm text-foreground whitespace-pre-wrap leading-relaxed">
              {runbook.query_template}
            </pre>
          </div>

          {/* Parameters */}
          {hasParams && (
            <div className="rounded-xl border border-border bg-card/60 p-4 space-y-4">
              <p className="text-xs font-semibold uppercase tracking-widest text-muted-foreground">
                Parameters
              </p>
              <div className="grid gap-3 sm:grid-cols-2">
                {runbook.parameters.map((p) => (
                  <div key={p.name} className="space-y-1.5">
                    <Label className="text-xs flex items-center gap-1">
                      {`{{${p.name}}}`}
                      {p.required && <span className="text-destructive">*</span>}
                    </Label>
                    {p.description && (
                      <p className="text-[10px] text-muted-foreground">{p.description}</p>
                    )}
                    <Input
                      value={params[p.name] ?? ""}
                      onChange={(e) => setParams((prev) => ({ ...prev, [p.name]: e.target.value }))}
                      placeholder={p.default || `Enter ${p.name}`}
                      className="h-8 text-sm bg-secondary/40 font-mono"
                    />
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Investigation steps list */}
          {hasSteps && !investigationResult && (
            <div className="rounded-xl border border-border bg-card/60 p-4 space-y-3">
              <p className="text-xs font-semibold uppercase tracking-widest text-muted-foreground">
                Investigation steps
              </p>
              <ol className="space-y-2">
                {runbook.investigation_steps.map((step, i) => (
                  <li key={i} className="flex gap-3 text-sm">
                    <span className="flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-primary/20 text-[10px] font-bold text-primary">
                      {i + 1}
                    </span>
                    <span className="text-muted-foreground leading-relaxed">{step}</span>
                  </li>
                ))}
              </ol>
              <button
                onClick={runInvestigation}
                disabled={isBusy}
                className="mt-1 flex items-center gap-1.5 text-xs text-primary hover:text-primary/80 transition-colors disabled:opacity-50"
              >
                <Search className="h-3 w-3" />
                Run all {runbook.investigation_steps.length} steps sequentially
              </button>
            </div>
          )}

          {/* Error */}
          {error && (
            <p className="text-sm text-destructive rounded-lg border border-destructive/30 bg-destructive/10 px-4 py-3">
              {error}
            </p>
          )}

          {/* Simple run result */}
          {result && (
            <div className="rounded-xl border border-primary/30 bg-card/60 p-4 space-y-3">
              <div className="flex items-center gap-2">
                <div className="h-7 w-7 rounded-full bg-primary/20 flex items-center justify-center">
                  <Bot className="h-3.5 w-3.5 text-primary" />
                </div>
                <p className="text-xs font-semibold uppercase tracking-widest text-muted-foreground">
                  Agent response
                </p>
              </div>
              <div className="text-xs font-mono text-muted-foreground/70 bg-secondary/40 rounded px-3 py-1.5">
                {result.resolved_query}
              </div>
              <p className="text-sm leading-relaxed text-foreground whitespace-pre-wrap">
                {result.answer ?? "No answer returned."}
              </p>
              <CitationsPanel citations={result.citations ?? []} />
              <Button variant="ghost" size="sm" onClick={runRunbook} disabled={isBusy} className="gap-1.5 text-xs">
                <RefreshCw className="h-3 w-3" /> Run again
              </Button>
            </div>
          )}

          {/* Investigation result */}
          {investigationResult && (
            <>
              <InvestigationReport result={investigationResult} />
              <Button variant="ghost" size="sm" onClick={runInvestigation} disabled={isBusy} className="gap-1.5 text-xs">
                <RefreshCw className="h-3 w-3" /> Re-investigate
              </Button>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
