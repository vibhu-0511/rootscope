"use client";

import { useEffect, useState } from "react";
import {
  Plus,
  Loader2,
  Trash2,
  Play,
  Square,
  Terminal,
  CheckCircle,
  XCircle,
} from "lucide-react";

import { api, apiErrorMessage } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";

interface LogStream {
  id: string;
  name: string;
  container_name: string | null;
  docker_host: string;
  log_levels: string[];
  keyword_filters: string[];
  retention_hours: number;
  is_active: boolean;
  last_ingested_at: string | null;
  error_count: number;
  created_at: string;
}

interface TestResult {
  ok: boolean;
  message: string;
  container_status: string | null;
  recent_log_sample: string | null;
}

function AddStreamForm({ onCreated }: { onCreated: () => void }) {
  const [open, setOpen] = useState(false);
  const [name, setName] = useState("");
  const [containerName, setContainerName] = useState("");
  const [dockerHost, setDockerHost] = useState("unix:///var/run/docker.sock");
  const [logLevels, setLogLevels] = useState("ERROR,WARN");
  const [keywords, setKeywords] = useState("");
  const [retentionHours, setRetentionHours] = useState("168");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      await api.post("/api/log-streams", {
        name,
        container_name: containerName || undefined,
        docker_host: dockerHost,
        log_levels: logLevels.split(",").map((l) => l.trim().toUpperCase()).filter(Boolean),
        keyword_filters: keywords
          ? keywords.split(",").map((k) => k.trim()).filter(Boolean)
          : [],
        retention_hours: parseInt(retentionHours, 10) || 168,
      });
      setName(""); setContainerName(""); setKeywords("");
      setOpen(false);
      onCreated();
    } catch (err) {
      setError(apiErrorMessage(err, "Failed to create log stream"));
    } finally {
      setSubmitting(false);
    }
  }

  if (!open) {
    return (
      <Button onClick={() => setOpen(true)} className="gap-2">
        <Plus className="h-4 w-4" /> Add log stream
      </Button>
    );
  }

  return (
    <Card className="border-primary/30">
      <CardHeader className="pb-3">
        <CardTitle className="text-sm">New log stream</CardTitle>
      </CardHeader>
      <CardContent>
        <form onSubmit={onSubmit} className="space-y-3">
          <div className="grid gap-3 sm:grid-cols-2">
            <div className="space-y-1.5">
              <Label className="text-xs">Name *</Label>
              <Input
                required
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="API service logs"
              />
            </div>
            <div className="space-y-1.5">
              <Label className="text-xs">Container name</Label>
              <Input
                value={containerName}
                onChange={(e) => setContainerName(e.target.value)}
                placeholder="api-service"
              />
            </div>
          </div>
          <div className="space-y-1.5">
            <Label className="text-xs">Docker host</Label>
            <Input
              value={dockerHost}
              onChange={(e) => setDockerHost(e.target.value)}
              className="font-mono text-xs"
            />
          </div>
          <div className="grid gap-3 sm:grid-cols-2">
            <div className="space-y-1.5">
              <Label className="text-xs">Log levels (comma-separated)</Label>
              <Input
                value={logLevels}
                onChange={(e) => setLogLevels(e.target.value)}
                placeholder="ERROR,WARN"
              />
            </div>
            <div className="space-y-1.5">
              <Label className="text-xs">Keyword filters (optional)</Label>
              <Input
                value={keywords}
                onChange={(e) => setKeywords(e.target.value)}
                placeholder="timeout, OOM, panic"
              />
            </div>
          </div>
          <div className="space-y-1.5">
            <Label className="text-xs">Retention (hours)</Label>
            <Input
              type="number"
              value={retentionHours}
              onChange={(e) => setRetentionHours(e.target.value)}
              min={1}
              max={8760}
              className="w-32"
            />
          </div>
          {error && <p className="text-xs text-destructive">{error}</p>}
          <div className="flex gap-2">
            <Button type="submit" disabled={submitting} size="sm">
              {submitting && <Loader2 className="mr-2 h-3.5 w-3.5 animate-spin" />}
              Create
            </Button>
            <Button type="button" variant="ghost" size="sm" onClick={() => setOpen(false)}>
              Cancel
            </Button>
          </div>
        </form>
      </CardContent>
    </Card>
  );
}

export default function LogStreamsPage() {
  const [streams, setStreams] = useState<LogStream[]>([]);
  const [loading, setLoading] = useState(true);
  const [testResults, setTestResults] = useState<Record<string, TestResult>>({});
  const [toggling, setToggling] = useState<Set<string>>(new Set());

  const load = async () => {
    try {
      const { data } = await api.get<LogStream[]>("/api/log-streams");
      setStreams(data);
    } catch {
      /* ignore */
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, []);

  async function testConnection(id: string) {
    try {
      const { data } = await api.post<TestResult>(`/api/log-streams/${id}/test`);
      setTestResults((prev) => ({ ...prev, [id]: data }));
    } catch {
      /* ignore */
    }
  }

  async function toggleActive(stream: LogStream) {
    setToggling((prev) => new Set(prev).add(stream.id));
    try {
      const endpoint = stream.is_active ? "stop" : "start";
      const { data } = await api.post<LogStream>(
        `/api/log-streams/${stream.id}/${endpoint}`,
      );
      setStreams((prev) => prev.map((s) => (s.id === stream.id ? data : s)));
    } finally {
      setToggling((prev) => {
        const s = new Set(prev);
        s.delete(stream.id);
        return s;
      });
    }
  }

  async function deleteStream(id: string) {
    if (!confirm("Delete this log stream and all its entries?")) return;
    await api.delete(`/api/log-streams/${id}`);
    setStreams((prev) => prev.filter((s) => s.id !== id));
  }

  return (
    <div className="p-6 space-y-6 max-w-3xl">
      <div>
        <h1 className="text-2xl font-semibold">Log streams</h1>
        <p className="text-sm text-muted-foreground mt-1">
          Tail Docker container logs, embed errors, and make them queryable via the agent.
        </p>
      </div>

      {loading ? (
        <div className="flex items-center gap-2 text-sm text-muted-foreground">
          <Loader2 className="h-4 w-4 animate-spin" /> Loading…
        </div>
      ) : streams.length === 0 ? (
        <p className="text-sm text-muted-foreground">No log streams yet.</p>
      ) : (
        <div className="space-y-3">
          {streams.map((s) => (
            <Card key={s.id} className="bg-card/60">
              <CardContent className="p-4">
                <div className="flex items-start justify-between gap-4">
                  <div className="flex-1 min-w-0 space-y-1.5">
                    <div className="flex items-center gap-2 flex-wrap">
                      <Terminal className="h-4 w-4 text-primary shrink-0" />
                      <span className="font-medium">{s.name}</span>
                      {s.is_active ? (
                        <Badge variant="success" className="text-[10px]">Active</Badge>
                      ) : (
                        <Badge variant="outline" className="text-[10px]">Stopped</Badge>
                      )}
                      {s.error_count > 0 && (
                        <Badge variant="destructive" className="text-[10px]">
                          {s.error_count} errors
                        </Badge>
                      )}
                    </div>

                    {s.container_name && (
                      <p className="font-mono text-xs text-muted-foreground">
                        container: {s.container_name}
                      </p>
                    )}

                    <div className="flex flex-wrap gap-1.5">
                      {s.log_levels.map((lv) => (
                        <Badge
                          key={lv}
                          variant={lv === "ERROR" ? "destructive" : "secondary"}
                          className="text-[10px]"
                        >
                          {lv}
                        </Badge>
                      ))}
                      {s.keyword_filters.map((kw) => (
                        <Badge key={kw} variant="outline" className="text-[10px]">
                          {kw}
                        </Badge>
                      ))}
                    </div>

                    {s.last_ingested_at && (
                      <p className="text-xs text-muted-foreground">
                        Last ingested:{" "}
                        {new Date(s.last_ingested_at).toLocaleString()}
                      </p>
                    )}

                    {testResults[s.id] && (
                      <div
                        className={cn(
                          "flex items-start gap-1.5 text-xs rounded-lg px-2 py-1.5 mt-1",
                          testResults[s.id].ok
                            ? "bg-green-500/10 text-green-400"
                            : "bg-destructive/10 text-destructive",
                        )}
                      >
                        {testResults[s.id].ok ? (
                          <CheckCircle className="h-3.5 w-3.5 shrink-0 mt-0.5" />
                        ) : (
                          <XCircle className="h-3.5 w-3.5 shrink-0 mt-0.5" />
                        )}
                        <div>
                          <p>{testResults[s.id].message}</p>
                          {testResults[s.id].recent_log_sample && (
                            <pre className="mt-1 text-[10px] opacity-70 line-clamp-3 font-mono whitespace-pre-wrap">
                              {testResults[s.id].recent_log_sample}
                            </pre>
                          )}
                        </div>
                      </div>
                    )}
                  </div>

                  <div className="flex items-center gap-2 shrink-0">
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() => testConnection(s.id)}
                      className="text-xs"
                    >
                      Test
                    </Button>
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() => toggleActive(s)}
                      disabled={toggling.has(s.id)}
                      title={s.is_active ? "Stop" : "Start"}
                    >
                      {toggling.has(s.id) ? (
                        <Loader2 className="h-3.5 w-3.5 animate-spin" />
                      ) : s.is_active ? (
                        <Square className="h-3.5 w-3.5 text-destructive" />
                      ) : (
                        <Play className="h-3.5 w-3.5 text-green-400" />
                      )}
                    </Button>
                    <Button
                      size="sm"
                      variant="ghost"
                      onClick={() => deleteStream(s.id)}
                    >
                      <Trash2 className="h-3.5 w-3.5 text-destructive" />
                    </Button>
                  </div>
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      )}

      <AddStreamForm onCreated={load} />
    </div>
  );
}
