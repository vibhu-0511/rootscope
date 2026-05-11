"use client";

import { useEffect, useState } from "react";
import { Plus, Trash2, RefreshCw, CheckCircle, XCircle, Loader2, ExternalLink } from "lucide-react";

import { api, apiErrorMessage } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";

type SourceType = "jira" | "confluence" | "gitlab";

interface DataSource {
  id: string;
  source_type: SourceType;
  name: string;
  config: Record<string, string>;
  webhook_url: string;
  is_active: boolean;
  last_sync_at: string | null;
  last_sync_status: string | null;
  error_message: string | null;
}

const SOURCE_LABELS: Record<SourceType, string> = {
  jira: "Jira",
  confluence: "Confluence",
  gitlab: "GitLab",
};

function StatusBadge({ status }: { status: string | null }) {
  if (!status) return <span className="text-xs text-muted-foreground">Never synced</span>;
  const colors: Record<string, string> = {
    success: "text-green-600",
    running: "text-blue-600",
    failure: "text-destructive",
    pending: "text-yellow-600",
  };
  return (
    <span className={`text-xs font-medium ${colors[status] ?? "text-muted-foreground"}`}>
      {status.charAt(0).toUpperCase() + status.slice(1)}
    </span>
  );
}

function AddDataSourceForm({ onCreated }: { onCreated: () => void }) {
  const [type, setType] = useState<SourceType>("jira");
  const [name, setName] = useState("");
  const [baseUrl, setBaseUrl] = useState("");
  const [projectKey, setProjectKey] = useState("");
  const [spaceKey, setSpaceKey] = useState("");
  const [projectId, setProjectId] = useState("");
  const [token, setToken] = useState("");
  const [username, setUsername] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      const config: Record<string, string> = { base_url: baseUrl };
      if (type === "jira") config.project_key = projectKey;
      if (type === "confluence") config.space_key = spaceKey;
      if (type === "gitlab") config.project_id = projectId;

      await api.post("/api/data-sources", {
        source_type: type,
        name: name || `${SOURCE_LABELS[type]} — ${projectKey || spaceKey || projectId}`,
        config,
        credentials: { token, ...(username ? { username } : {}) },
      });
      setName(""); setBaseUrl(""); setProjectKey(""); setSpaceKey("");
      setProjectId(""); setToken(""); setUsername("");
      onCreated();
    } catch (err) {
      setError(apiErrorMessage(err, "Failed to add data source"));
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-base">Add data source</CardTitle>
      </CardHeader>
      <CardContent>
        <form className="space-y-4" onSubmit={onSubmit}>
          <div className="grid gap-4 sm:grid-cols-2">
            <div className="space-y-2">
              <Label>Type</Label>
              <Select value={type} onValueChange={(v) => setType(v as SourceType)}>
                <SelectTrigger><SelectValue /></SelectTrigger>
                <SelectContent>
                  <SelectItem value="jira">Jira</SelectItem>
                  <SelectItem value="confluence">Confluence</SelectItem>
                  <SelectItem value="gitlab">GitLab</SelectItem>
                </SelectContent>
              </Select>
            </div>
            <div className="space-y-2">
              <Label>Name (optional)</Label>
              <Input value={name} onChange={(e) => setName(e.target.value)} placeholder="My Jira" />
            </div>
          </div>

          <div className="space-y-2">
            <Label>Base URL</Label>
            <Input
              required
              value={baseUrl}
              onChange={(e) => setBaseUrl(e.target.value)}
              placeholder={
                type === "gitlab" ? "https://gitlab.com" : "https://yourcompany.atlassian.net"
              }
            />
          </div>

          {type === "jira" && (
            <div className="space-y-2">
              <Label>Project key</Label>
              <Input required value={projectKey} onChange={(e) => setProjectKey(e.target.value)} placeholder="PROJ" />
            </div>
          )}
          {type === "confluence" && (
            <div className="space-y-2">
              <Label>Space key</Label>
              <Input required value={spaceKey} onChange={(e) => setSpaceKey(e.target.value)} placeholder="ENG" />
            </div>
          )}
          {type === "gitlab" && (
            <div className="space-y-2">
              <Label>Project ID or path</Label>
              <Input required value={projectId} onChange={(e) => setProjectId(e.target.value)} placeholder="42 or group/repo" />
            </div>
          )}

          {(type === "jira" || type === "confluence") && (
            <div className="space-y-2">
              <Label>Username / email (for Basic Auth)</Label>
              <Input value={username} onChange={(e) => setUsername(e.target.value)} placeholder="user@company.com" />
            </div>
          )}

          <div className="space-y-2">
            <Label>API Token / Personal Access Token</Label>
            <Input required type="password" value={token} onChange={(e) => setToken(e.target.value)} />
          </div>

          {error && <p className="text-sm text-destructive">{error}</p>}
          <Button type="submit" disabled={submitting}>
            {submitting ? <Loader2 className="mr-2 h-4 w-4 animate-spin" /> : <Plus className="mr-2 h-4 w-4" />}
            Add data source
          </Button>
        </form>
      </CardContent>
    </Card>
  );
}

export default function DataSourcesPage() {
  const [sources, setSources] = useState<DataSource[]>([]);
  const [loading, setLoading] = useState(true);
  const [testResults, setTestResults] = useState<Record<string, { ok: boolean; message: string }>>({});
  const [syncing, setSyncing] = useState<Set<string>>(new Set());

  const load = async () => {
    try {
      const { data } = await api.get<DataSource[]>("/api/data-sources");
      setSources(data);
    } catch {
      /* error shown in form */
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { load(); }, []);

  async function testConnection(id: string) {
    const { data } = await api.post<{ ok: boolean; message: string }>(`/api/data-sources/${id}/test`);
    setTestResults((prev) => ({ ...prev, [id]: data }));
  }

  async function triggerSync(id: string) {
    setSyncing((prev) => new Set(prev).add(id));
    try {
      await api.post(`/api/data-sources/${id}/sync`);
      setTimeout(load, 2000);
    } finally {
      setSyncing((prev) => { const s = new Set(prev); s.delete(id); return s; });
    }
  }

  async function deleteSource(id: string) {
    if (!confirm("Delete this data source and all its indexed documents?")) return;
    await api.delete(`/api/data-sources/${id}`);
    load();
  }

  return (
    <div className="p-6 space-y-6 max-w-4xl">
      <div>
        <h1 className="text-2xl font-semibold">Data sources</h1>
        <p className="text-sm text-muted-foreground mt-1">
          Connect Jira, Confluence, and GitLab to index your team's knowledge.
        </p>
      </div>

      {loading ? (
        <div className="flex items-center gap-2 text-sm text-muted-foreground">
          <Loader2 className="h-4 w-4 animate-spin" /> Loading…
        </div>
      ) : sources.length === 0 ? (
        <p className="text-sm text-muted-foreground">No data sources yet. Add one below.</p>
      ) : (
        <div className="space-y-3">
          {sources.map((ds) => (
            <Card key={ds.id}>
              <CardContent className="p-4">
                <div className="flex items-start justify-between gap-4">
                  <div className="space-y-1">
                    <div className="flex items-center gap-2">
                      <span className="font-medium">{ds.name}</span>
                      <span className="text-xs text-muted-foreground bg-muted px-1.5 py-0.5 rounded">
                        {SOURCE_LABELS[ds.source_type as SourceType]}
                      </span>
                    </div>
                    <div className="flex items-center gap-3 text-xs text-muted-foreground">
                      <StatusBadge status={ds.last_sync_status} />
                      {ds.last_sync_at && (
                        <span>Last synced {new Date(ds.last_sync_at).toLocaleDateString()}</span>
                      )}
                    </div>
                    {ds.error_message && (
                      <p className="text-xs text-destructive mt-1">{ds.error_message}</p>
                    )}
                    {testResults[ds.id] && (
                      <div className={`flex items-center gap-1 text-xs mt-1 ${testResults[ds.id].ok ? "text-green-600" : "text-destructive"}`}>
                        {testResults[ds.id].ok ? <CheckCircle className="h-3 w-3" /> : <XCircle className="h-3 w-3" />}
                        {testResults[ds.id].message}
                      </div>
                    )}
                    <div className="flex items-center gap-1 text-xs text-muted-foreground mt-1">
                      <span>Webhook:</span>
                      <a href={ds.webhook_url} className="flex items-center gap-0.5 hover:underline" target="_blank" rel="noreferrer">
                        {ds.webhook_url.slice(0, 60)}… <ExternalLink className="h-3 w-3" />
                      </a>
                    </div>
                  </div>
                  <div className="flex items-center gap-2 shrink-0">
                    <Button size="sm" variant="outline" onClick={() => testConnection(ds.id)}>
                      Test
                    </Button>
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() => triggerSync(ds.id)}
                      disabled={syncing.has(ds.id)}
                    >
                      {syncing.has(ds.id) ? (
                        <Loader2 className="h-4 w-4 animate-spin" />
                      ) : (
                        <RefreshCw className="h-4 w-4" />
                      )}
                    </Button>
                    <Button size="sm" variant="ghost" onClick={() => deleteSource(ds.id)}>
                      <Trash2 className="h-4 w-4 text-destructive" />
                    </Button>
                  </div>
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      )}

      <AddDataSourceForm onCreated={load} />
    </div>
  );
}
