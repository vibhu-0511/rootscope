"use client";

import { useEffect, useState } from "react";
import {
  BarChart3,
  TrendingUp,
  Zap,
  Database,
  CheckCircle2,
  Loader2,
  PlayCircle,
  AlertCircle,
} from "lucide-react";
import {
  LineChart,
  Line,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  Legend,
} from "recharts";

import { api } from "@/lib/api";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";

// ─── Types ───────────────────────────────────────────────────────────────────

interface Overview {
  period_days: number;
  total_queries: number;
  avg_latency_ms: number | null;
  cache_hit_rate: number | null;
  avg_faithfulness: number | null;
  total_tokens_in: number;
  total_tokens_out: number;
  total_tokens_cached: number;
}

interface TimeseriesPoint {
  date: string;
  query_count: number;
  avg_latency_ms: number | null;
  avg_faithfulness: number | null;
  cache_hits: number;
}

interface EvalRun {
  id: string;
  eval_dataset_version: string | null;
  total_queries: number | null;
  recall_at_1: number | null;
  recall_at_5: number | null;
  recall_at_10: number | null;
  mrr: number | null;
  avg_faithfulness: number | null;
  created_at: string;
}

// ─── Stat card ────────────────────────────────────────────────────────────────

function StatCard({
  label,
  value,
  sub,
  icon: Icon,
  trend,
}: {
  label: string;
  value: string;
  sub?: string;
  icon: React.ComponentType<{ className?: string }>;
  trend?: "up" | "down" | "neutral";
}) {
  return (
    <Card className="bg-card/60">
      <CardContent className="p-4">
        <div className="flex items-start justify-between">
          <div>
            <p className="text-xs text-muted-foreground">{label}</p>
            <p className="mt-1 text-2xl font-semibold text-foreground">{value}</p>
            {sub && <p className="mt-0.5 text-xs text-muted-foreground">{sub}</p>}
          </div>
          <div className="rounded-lg bg-primary/15 p-2">
            <Icon className="h-4 w-4 text-primary" />
          </div>
        </div>
      </CardContent>
    </Card>
  );
}

// ─── Eval run row ─────────────────────────────────────────────────────────────

function EvalRow({ run }: { run: EvalRun }) {
  const recall5 = run.recall_at_5 ?? 0;
  const faith = run.avg_faithfulness ?? 0;
  const pass = recall5 >= 0.70 && faith >= 0.70;

  return (
    <div className="flex items-center gap-4 rounded-lg border border-border bg-card/40 px-4 py-3">
      <div className={cn("h-2 w-2 rounded-full shrink-0", pass ? "bg-green-400" : "bg-destructive")} />
      <div className="flex-1 min-w-0">
        <p className="text-xs text-muted-foreground">
          {new Date(run.created_at).toLocaleString()}
          {run.eval_dataset_version && (
            <span className="ml-2 text-[10px] bg-secondary rounded px-1">v{run.eval_dataset_version}</span>
          )}
        </p>
      </div>
      {[
        { label: "R@1", val: run.recall_at_1 },
        { label: "R@5", val: run.recall_at_5 },
        { label: "MRR", val: run.mrr },
        { label: "Faith", val: run.avg_faithfulness },
      ].map(({ label, val }) => (
        <div key={label} className="text-center min-w-[48px]">
          <p className={cn(
            "text-sm font-mono font-semibold",
            val !== null && val < 0.7 ? "text-destructive" : "text-foreground",
          )}>
            {val !== null ? val.toFixed(2) : "—"}
          </p>
          <p className="text-[10px] text-muted-foreground">{label}</p>
        </div>
      ))}
      <Badge variant={pass ? "success" : "destructive"} className="text-[10px] shrink-0">
        {pass ? "Pass" : "Fail"}
      </Badge>
    </div>
  );
}

// ─── Custom chart tooltip ──────────────────────────────────────────────────

function ChartTooltip({ active, payload, label }: any) {
  if (!active || !payload?.length) return null;
  return (
    <div className="rounded-lg border border-border bg-card px-3 py-2 text-xs shadow-lg">
      <p className="font-medium text-muted-foreground mb-1">{label}</p>
      {payload.map((p: any) => (
        <p key={p.name} style={{ color: p.color }}>
          {p.name}: {typeof p.value === "number" ? p.value.toFixed(p.value < 10 ? 2 : 0) : p.value}
        </p>
      ))}
    </div>
  );
}

// ─── Main page ────────────────────────────────────────────────────────────────

export default function AnalyticsPage() {
  const [overview, setOverview] = useState<Overview | null>(null);
  const [timeseries, setTimeseries] = useState<TimeseriesPoint[]>([]);
  const [evalRuns, setEvalRuns] = useState<EvalRun[]>([]);
  const [loading, setLoading] = useState(true);
  const [triggeringEval, setTriggeringEval] = useState(false);
  const [days, setDays] = useState(30);

  const load = async () => {
    setLoading(true);
    try {
      const [ov, ts, er] = await Promise.all([
        api.get<Overview>(`/api/analytics/overview?days=${days}`),
        api.get<TimeseriesPoint[]>(`/api/analytics/timeseries?days=${days}`),
        api.get<EvalRun[]>("/api/analytics/eval-runs?limit=10"),
      ]);
      setOverview(ov.data);
      setTimeseries(ts.data);
      setEvalRuns(er.data);
    } catch { /* ignore */ } finally { setLoading(false); }
  };

  useEffect(() => { load(); }, [days]);

  async function triggerEval() {
    setTriggeringEval(true);
    try {
      await api.post("/api/analytics/eval-runs", {});
      setTimeout(load, 2000);
    } finally { setTriggeringEval(false); }
  }

  if (loading && !overview) {
    return (
      <div className="flex h-full items-center justify-center">
        <Loader2 className="h-5 w-5 animate-spin text-muted-foreground" />
      </div>
    );
  }

  const ov = overview;
  const totalTokens = (ov?.total_tokens_in ?? 0) + (ov?.total_tokens_out ?? 0);
  const tokenSavings = ov?.total_tokens_cached
    ? Math.round((ov.total_tokens_cached / Math.max(totalTokens, 1)) * 100)
    : 0;

  return (
    <div className="flex h-full flex-col">
      {/* Header */}
      <div
        className="flex items-center justify-between px-6 py-5"
        style={{ borderBottom: "1px solid hsl(var(--border))" }}
      >
        <div>
          <h1 className="text-xl font-semibold">Analytics</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Query volume, latency, cache efficiency, and retrieval quality.
          </p>
        </div>
        <div className="flex items-center gap-3">
          {/* Period selector */}
          <div className="flex rounded-lg border border-border overflow-hidden text-xs">
            {[7, 30, 90].map((d) => (
              <button
                key={d}
                onClick={() => setDays(d)}
                className={cn(
                  "px-3 py-1.5 transition-colors",
                  days === d ? "bg-primary text-primary-foreground" : "text-muted-foreground hover:bg-secondary",
                )}
              >
                {d}d
              </button>
            ))}
          </div>
          <button
            onClick={triggerEval}
            disabled={triggeringEval}
            className="flex items-center gap-1.5 rounded-lg border border-border px-3 py-1.5 text-xs text-muted-foreground hover:bg-secondary hover:text-foreground transition-colors disabled:opacity-50"
          >
            {triggeringEval ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
            ) : (
              <PlayCircle className="h-3.5 w-3.5" />
            )}
            Run eval
          </button>
        </div>
      </div>

      <div className="flex-1 overflow-y-auto p-6 space-y-6">
        {/* Stats row */}
        <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
          <StatCard
            label={`Queries (${days}d)`}
            value={String(ov?.total_queries ?? 0)}
            icon={BarChart3}
          />
          <StatCard
            label="Avg latency"
            value={ov?.avg_latency_ms ? `${(ov.avg_latency_ms / 1000).toFixed(1)}s` : "—"}
            icon={Zap}
          />
          <StatCard
            label="Cache hit rate"
            value={ov?.cache_hit_rate !== null ? `${Math.round((ov?.cache_hit_rate ?? 0) * 100)}%` : "—"}
            sub={tokenSavings > 0 ? `${tokenSavings}% token savings` : undefined}
            icon={Database}
          />
          <StatCard
            label="Avg faithfulness"
            value={ov?.avg_faithfulness !== null ? (ov?.avg_faithfulness ?? 0).toFixed(2) : "—"}
            sub={ov?.avg_faithfulness !== null ? (
              (ov?.avg_faithfulness ?? 0) >= 0.75 ? "Above threshold" : "Below 0.75 target"
            ) : undefined}
            icon={CheckCircle2}
          />
        </div>

        {/* Charts */}
        {timeseries.length > 0 && (
          <div className="grid gap-4 lg:grid-cols-2">
            {/* Query volume */}
            <Card className="bg-card/60">
              <CardHeader className="pb-2">
                <CardTitle className="text-sm">Query volume</CardTitle>
              </CardHeader>
              <CardContent>
                <ResponsiveContainer width="100%" height={180}>
                  <BarChart data={timeseries} margin={{ top: 0, right: 8, left: -20, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="hsl(var(--border))" />
                    <XAxis
                      dataKey="date"
                      tick={{ fontSize: 10, fill: "hsl(var(--muted-foreground))" }}
                      tickFormatter={(v) => v.slice(5)}
                    />
                    <YAxis tick={{ fontSize: 10, fill: "hsl(var(--muted-foreground))" }} />
                    <Tooltip content={<ChartTooltip />} />
                    <Bar dataKey="query_count" name="Queries" fill="hsl(var(--primary))" radius={[3, 3, 0, 0]} opacity={0.8} />
                    <Bar dataKey="cache_hits" name="Cache hits" fill="hsl(142 71% 45%)" radius={[3, 3, 0, 0]} opacity={0.7} />
                  </BarChart>
                </ResponsiveContainer>
              </CardContent>
            </Card>

            {/* Latency + faithfulness */}
            <Card className="bg-card/60">
              <CardHeader className="pb-2">
                <CardTitle className="text-sm">Latency & quality</CardTitle>
              </CardHeader>
              <CardContent>
                <ResponsiveContainer width="100%" height={180}>
                  <LineChart data={timeseries} margin={{ top: 0, right: 8, left: -20, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="hsl(var(--border))" />
                    <XAxis
                      dataKey="date"
                      tick={{ fontSize: 10, fill: "hsl(var(--muted-foreground))" }}
                      tickFormatter={(v) => v.slice(5)}
                    />
                    <YAxis
                      yAxisId="left"
                      tick={{ fontSize: 10, fill: "hsl(var(--muted-foreground))" }}
                      tickFormatter={(v) => `${(v / 1000).toFixed(1)}s`}
                    />
                    <YAxis
                      yAxisId="right"
                      orientation="right"
                      domain={[0, 1]}
                      tick={{ fontSize: 10, fill: "hsl(var(--muted-foreground))" }}
                    />
                    <Tooltip content={<ChartTooltip />} />
                    <Legend
                      wrapperStyle={{ fontSize: "10px", color: "hsl(var(--muted-foreground))" }}
                    />
                    <Line
                      yAxisId="left"
                      type="monotone"
                      dataKey="avg_latency_ms"
                      name="Latency"
                      stroke="hsl(var(--primary))"
                      strokeWidth={2}
                      dot={false}
                    />
                    <Line
                      yAxisId="right"
                      type="monotone"
                      dataKey="avg_faithfulness"
                      name="Faithfulness"
                      stroke="hsl(142 71% 45%)"
                      strokeWidth={2}
                      dot={false}
                    />
                  </LineChart>
                </ResponsiveContainer>
              </CardContent>
            </Card>
          </div>
        )}

        {/* Eval runs */}
        <div>
          <div className="mb-3 flex items-center justify-between">
            <h2 className="text-sm font-semibold">Evaluation runs</h2>
            <p className="text-xs text-muted-foreground">
              Recall@5 ≥ 0.70 and Faithfulness ≥ 0.70 required to pass
            </p>
          </div>

          {evalRuns.length === 0 ? (
            <div className="flex items-center gap-3 rounded-xl border border-border bg-card/40 px-4 py-5 text-sm text-muted-foreground">
              <AlertCircle className="h-4 w-4 shrink-0" />
              No eval runs yet. Click "Run eval" to benchmark retrieval quality.
            </div>
          ) : (
            <div className="space-y-2">
              {evalRuns.map((r) => <EvalRow key={r.id} run={r} />)}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
