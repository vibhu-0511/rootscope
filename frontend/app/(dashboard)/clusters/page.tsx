"use client";

import { useEffect, useState } from "react";
import {
  AlertCircle,
  Layers,
  Loader2,
  PlayCircle,
  RefreshCw,
  TrendingUp,
} from "lucide-react";

import { api } from "@/lib/api";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";

// ─── Types ───────────────────────────────────────────────────────────────────

interface ClusterSummary {
  cluster_id: number;
  label: string;
  size: number;
  top_issues: string[];
  avg_priority: string | null;
  first_seen: string | null;
  last_seen: string | null;
}

interface ClusterRun {
  id: string;
  workspace_id: string;
  ran_at: string;
  num_clusters: number;
  num_noise_points: number;
  clusters: ClusterSummary[];
}

// ─── Priority badge ───────────────────────────────────────────────────────────

const PRIORITY_VARIANT: Record<string, "destructive" | "warning" | "info" | "default"> = {
  Critical: "destructive",
  High: "destructive",
  Medium: "warning",
  Low: "info",
};

function PriorityBadge({ priority }: { priority: string | null }) {
  if (!priority) return null;
  const variant = PRIORITY_VARIANT[priority] ?? "default";
  return (
    <Badge variant={variant} className="text-[10px]">
      {priority}
    </Badge>
  );
}

// ─── Cluster card ─────────────────────────────────────────────────────────────

function ClusterCard({ cluster, rank }: { cluster: ClusterSummary; rank: number }) {
  const isLarge = cluster.size >= 10;
  return (
    <Card
      className={cn(
        "bg-card/60 border-border transition-all hover:border-primary/40 hover:shadow-md",
        isLarge && "border-yellow-500/30",
      )}
    >
      <CardHeader className="pb-2 pt-4 px-4">
        <div className="flex items-start justify-between gap-2">
          <div className="flex items-center gap-2 flex-1 min-w-0">
            <span className="text-[10px] font-mono text-muted-foreground/60 shrink-0">
              #{rank}
            </span>
            <CardTitle className="text-sm font-semibold leading-snug line-clamp-2">
              {cluster.label}
            </CardTitle>
          </div>
          <div className="flex items-center gap-1.5 shrink-0">
            <PriorityBadge priority={cluster.avg_priority} />
            <Badge
              variant={isLarge ? "warning" : "secondary"}
              className="text-[10px] tabular-nums"
            >
              {cluster.size} issues
            </Badge>
          </div>
        </div>
      </CardHeader>

      <CardContent className="px-4 pb-4">
        {/* Issue keys */}
        <div className="flex flex-wrap gap-1.5 mt-1">
          {cluster.top_issues.map((key) => (
            <span
              key={key}
              className="rounded bg-secondary/70 px-1.5 py-0.5 font-mono text-[10px] text-muted-foreground"
            >
              {key}
            </span>
          ))}
          {cluster.size > cluster.top_issues.length && (
            <span className="rounded bg-secondary/40 px-1.5 py-0.5 font-mono text-[10px] text-muted-foreground/60">
              +{cluster.size - cluster.top_issues.length} more
            </span>
          )}
        </div>

        {/* Timestamps */}
        {cluster.last_seen && (
          <p className="mt-2 text-[10px] text-muted-foreground/60">
            Last seen: {new Date(cluster.last_seen).toLocaleDateString()}
          </p>
        )}
      </CardContent>
    </Card>
  );
}

// ─── Empty state ──────────────────────────────────────────────────────────────

function EmptyState({ onTrigger, triggering }: { onTrigger: () => void; triggering: boolean }) {
  return (
    <div className="flex flex-col items-center justify-center py-20 text-center">
      <div className="mb-4 flex h-14 w-14 items-center justify-center rounded-2xl bg-primary/10">
        <Layers className="h-6 w-6 text-primary/60" />
      </div>
      <h3 className="text-sm font-semibold text-foreground">No clusters yet</h3>
      <p className="mt-1 max-w-xs text-xs text-muted-foreground">
        Run clustering to discover recurring issue patterns across your Jira board.
        Runs automatically every night.
      </p>
      <button
        onClick={onTrigger}
        disabled={triggering}
        className="mt-5 flex items-center gap-1.5 rounded-lg bg-primary/15 px-4 py-2 text-xs font-medium text-primary hover:bg-primary/25 transition-colors disabled:opacity-50"
      >
        {triggering ? (
          <Loader2 className="h-3.5 w-3.5 animate-spin" />
        ) : (
          <PlayCircle className="h-3.5 w-3.5" />
        )}
        Run now
      </button>
    </div>
  );
}

// ─── Main page ────────────────────────────────────────────────────────────────

export default function ClustersPage() {
  const [run, setRun] = useState<ClusterRun | null>(null);
  const [loading, setLoading] = useState(true);
  const [triggering, setTriggering] = useState(false);
  const [queued, setQueued] = useState(false);

  async function load() {
    setLoading(true);
    try {
      const res = await api.get<{ runs: ClusterRun[]; total: number }>("/api/clusters");
      setRun(res.data.runs[0] ?? null);
    } catch {
      setRun(null);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => { load(); }, []);

  async function triggerCluster() {
    setTriggering(true);
    try {
      await api.post("/api/clusters/trigger", {});
      setQueued(true);
      // Poll after 5s
      setTimeout(() => { load(); setQueued(false); }, 5000);
    } finally {
      setTriggering(false);
    }
  }

  const clusters = run?.clusters ?? [];

  return (
    <div className="flex h-full flex-col">
      {/* Header */}
      <div
        className="flex items-center justify-between px-6 py-5"
        style={{ borderBottom: "1px solid hsl(var(--border))" }}
      >
        <div>
          <h1 className="text-xl font-semibold">Recurring Issues</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            HDBSCAN clusters of similar Jira issues — updated nightly.
          </p>
        </div>
        <div className="flex items-center gap-3">
          {run && (
            <p className="text-xs text-muted-foreground">
              Last run: {new Date(run.ran_at).toLocaleString()}
            </p>
          )}
          <button
            onClick={triggerCluster}
            disabled={triggering || queued}
            className="flex items-center gap-1.5 rounded-lg border border-border px-3 py-1.5 text-xs text-muted-foreground hover:bg-secondary hover:text-foreground transition-colors disabled:opacity-50"
          >
            {triggering ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
            ) : (
              <RefreshCw className="h-3.5 w-3.5" />
            )}
            {queued ? "Queued…" : "Re-run"}
          </button>
        </div>
      </div>

      {/* Body */}
      <div className="flex-1 overflow-y-auto p-6">
        {loading ? (
          <div className="flex h-full items-center justify-center">
            <Loader2 className="h-5 w-5 animate-spin text-muted-foreground" />
          </div>
        ) : clusters.length === 0 ? (
          <EmptyState onTrigger={triggerCluster} triggering={triggering} />
        ) : (
          <>
            {/* Stats strip */}
            <div className="mb-5 flex items-center gap-6 text-xs text-muted-foreground">
              <span className="flex items-center gap-1.5">
                <TrendingUp className="h-3.5 w-3.5 text-primary" />
                <strong className="text-foreground">{run!.num_clusters}</strong> clusters found
              </span>
              {run!.num_noise_points > 0 && (
                <span>
                  <strong className="text-foreground">{run!.num_noise_points}</strong> noise points
                </span>
              )}
              <span>
                <strong className="text-foreground">
                  {clusters.reduce((s, c) => s + c.size, 0)}
                </strong>{" "}
                total issues clustered
              </span>
            </div>

            {/* Cluster grid */}
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {clusters
                .sort((a, b) => b.size - a.size)
                .map((c, i) => (
                  <ClusterCard key={`${c.label}-${i}`} cluster={c} rank={i + 1} />
                ))}
            </div>

            {queued && (
              <div className="mt-5 flex items-center gap-2 rounded-lg border border-border bg-secondary/40 px-4 py-3 text-xs text-muted-foreground">
                <AlertCircle className="h-3.5 w-3.5 shrink-0" />
                Clustering queued — results will appear in a few seconds.
              </div>
            )}
          </>
        )}
      </div>
    </div>
  );
}
