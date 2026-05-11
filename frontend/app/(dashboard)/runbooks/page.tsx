"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import {
  Plus,
  PlayCircle,
  Loader2,
  Trash2,
  BookOpen,
  Tag,
  BarChart2,
  Clock,
  Search,
  Upload,
} from "lucide-react";

import { api, apiErrorMessage } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";

interface Runbook {
  id: string;
  name: string;
  description: string | null;
  query_template: string;
  parameters: Array<{ name: string; description: string; required: boolean }>;
  tags: string[];
  run_count: number;
  success_count: number;
  avg_helpful_rating: number | null;
  created_at: string;
  updated_at: string;
}

function RunbookCard({
  runbook,
  onDelete,
}: {
  runbook: Runbook;
  onDelete: (id: string) => void;
}) {
  const router = useRouter();
  const paramCount = runbook.parameters?.length ?? 0;

  return (
    <Card
      className="cursor-pointer hover:border-primary/50 transition-all bg-card/60"
      onClick={() => router.push(`/runbooks/${runbook.id}`)}
    >
      <CardContent className="p-4">
        <div className="flex items-start justify-between gap-3">
          <div className="flex-1 min-w-0 space-y-1.5">
            <div className="flex items-center gap-2">
              <BookOpen className="h-4 w-4 text-primary shrink-0" />
              <span className="font-medium truncate">{runbook.name}</span>
            </div>
            {runbook.description && (
              <p className="text-xs text-muted-foreground line-clamp-2 leading-relaxed">
                {runbook.description}
              </p>
            )}
            <p className="font-mono text-xs text-muted-foreground/70 truncate bg-secondary/40 rounded px-2 py-1">
              {runbook.query_template.slice(0, 80)}
              {runbook.query_template.length > 80 ? "…" : ""}
            </p>
            <div className="flex flex-wrap items-center gap-2 pt-0.5">
              {paramCount > 0 && (
                <Badge variant="outline" className="text-[10px] gap-1">
                  <Search className="h-2.5 w-2.5" />
                  {paramCount} param{paramCount > 1 ? "s" : ""}
                </Badge>
              )}
              {(runbook.tags ?? []).map((t) => (
                <Badge key={t} variant="secondary" className="text-[10px]">
                  {t}
                </Badge>
              ))}
            </div>
          </div>
          <div className="flex flex-col items-end gap-2 shrink-0">
            <button
              onClick={(e) => { e.stopPropagation(); onDelete(runbook.id); }}
              className="rounded p-1 text-muted-foreground hover:text-destructive transition-colors"
            >
              <Trash2 className="h-3.5 w-3.5" />
            </button>
            <div className="text-right">
              <div className="flex items-center gap-1 text-xs text-muted-foreground">
                <BarChart2 className="h-3 w-3" />
                <span>{runbook.run_count} runs</span>
              </div>
              {runbook.avg_helpful_rating !== null && (
                <div className="text-[10px] text-muted-foreground mt-0.5">
                  ★ {runbook.avg_helpful_rating.toFixed(1)}
                </div>
              )}
            </div>
          </div>
        </div>
      </CardContent>
    </Card>
  );
}

function CreateRunbookForm({ onCreated }: { onCreated: () => void }) {
  const [open, setOpen] = useState(false);
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [queryTemplate, setQueryTemplate] = useState("");
  const [tags, setTags] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      await api.post("/api/runbooks", {
        name,
        description: description || undefined,
        query_template: queryTemplate,
        tags: tags ? tags.split(",").map((t) => t.trim()).filter(Boolean) : [],
      });
      setName(""); setDescription(""); setQueryTemplate(""); setTags("");
      setOpen(false);
      onCreated();
    } catch (err) {
      setError(apiErrorMessage(err, "Failed to create runbook"));
    } finally {
      setSubmitting(false);
    }
  }

  if (!open) {
    return (
      <Button onClick={() => setOpen(true)} className="gap-2">
        <Plus className="h-4 w-4" /> New runbook
      </Button>
    );
  }

  return (
    <Card className="border-primary/30">
      <CardHeader className="pb-3">
        <CardTitle className="text-sm">New runbook</CardTitle>
      </CardHeader>
      <CardContent>
        <form onSubmit={onSubmit} className="space-y-3">
          <div className="grid gap-3 sm:grid-cols-2">
            <div className="space-y-1.5">
              <Label className="text-xs">Name *</Label>
              <Input value={name} onChange={(e) => setName(e.target.value)} required placeholder="Database connection error" />
            </div>
            <div className="space-y-1.5">
              <Label className="text-xs">Tags (comma-separated)</Label>
              <Input value={tags} onChange={(e) => setTags(e.target.value)} placeholder="database, incident" />
            </div>
          </div>
          <div className="space-y-1.5">
            <Label className="text-xs">Description</Label>
            <Input value={description} onChange={(e) => setDescription(e.target.value)} placeholder="When to use this runbook…" />
          </div>
          <div className="space-y-1.5">
            <Label className="text-xs">
              Query template *{" "}
              <span className="text-muted-foreground font-normal">— use {"{{param}}"} for placeholders</span>
            </Label>
            <textarea
              value={queryTemplate}
              onChange={(e) => setQueryTemplate(e.target.value)}
              required
              rows={3}
              placeholder="Why is {{service}} failing with {{error_code}}?"
              className="w-full rounded-md border border-border bg-secondary/40 px-3 py-2 text-sm resize-none focus:outline-none focus:ring-1 focus:ring-ring font-mono"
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

export default function RunbooksPage() {
  const [runbooks, setRunbooks] = useState<Runbook[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState("");
  const [importing, setImporting] = useState(false);

  const load = async () => {
    try {
      const { data } = await api.get<Runbook[]>("/api/runbooks");
      setRunbooks(data);
    } catch { /* ignore */ } finally { setLoading(false); }
  };

  useEffect(() => { load(); }, []);

  async function deleteRunbook(id: string) {
    if (!confirm("Delete this runbook?")) return;
    await api.delete(`/api/runbooks/${id}`);
    setRunbooks((prev) => prev.filter((r) => r.id !== id));
  }

  async function importYaml(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    setImporting(true);
    try {
      const form = new FormData();
      form.append("file", file);
      await api.post("/api/runbooks/import", form, {
        headers: { "Content-Type": "multipart/form-data" },
      });
      await load();
    } catch { /* ignore */ } finally {
      setImporting(false);
      e.target.value = "";
    }
  }

  const filtered = runbooks.filter((r) =>
    !search ||
    r.name.toLowerCase().includes(search.toLowerCase()) ||
    (r.description ?? "").toLowerCase().includes(search.toLowerCase()) ||
    r.tags.some((t) => t.toLowerCase().includes(search.toLowerCase())),
  );

  return (
    <div className="flex h-full flex-col">
      <div className="px-6 py-5" style={{ borderBottom: "1px solid hsl(var(--border))" }}>
        <div className="flex items-center justify-between gap-4">
          <div>
            <h1 className="text-xl font-semibold">Runbooks</h1>
            <p className="mt-1 text-sm text-muted-foreground">
              Saved investigation playbooks with parameter substitution.
            </p>
          </div>
          <div className="flex items-center gap-2">
            <label
              className={`flex cursor-pointer items-center gap-1.5 rounded-lg border border-border px-3 py-1.5 text-xs text-muted-foreground hover:bg-secondary hover:text-foreground transition-colors ${importing ? "opacity-50 pointer-events-none" : ""}`}
            >
              {importing ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
              ) : (
                <Upload className="h-3.5 w-3.5" />
              )}
              Import YAML
              <input
                type="file"
                accept=".yaml,.yml,text/yaml"
                className="hidden"
                onChange={importYaml}
                disabled={importing}
              />
            </label>
            <CreateRunbookForm onCreated={load} />
          </div>
        </div>
        {runbooks.length > 0 && (
          <div className="relative mt-3 max-w-sm">
            <Search className="absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-muted-foreground" />
            <Input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search runbooks…"
              className="pl-8 h-8 text-sm bg-secondary/40"
            />
          </div>
        )}
      </div>

      <div className="flex-1 overflow-y-auto p-6">
        {loading ? (
          <div className="flex items-center gap-2 text-sm text-muted-foreground">
            <Loader2 className="h-4 w-4 animate-spin" /> Loading…
          </div>
        ) : filtered.length === 0 ? (
          <div className="flex flex-col items-center justify-center py-20 text-center">
            <div className="flex h-14 w-14 items-center justify-center rounded-2xl bg-muted mb-4">
              <PlayCircle className="h-7 w-7 text-muted-foreground" />
            </div>
            <p className="text-sm font-medium">
              {search ? "No runbooks match your search" : "No runbooks yet"}
            </p>
            <p className="mt-1 max-w-xs text-xs text-muted-foreground">
              {search
                ? "Try a different search term."
                : "Create a runbook to save investigation queries with reusable parameters."}
            </p>
          </div>
        ) : (
          <div className="mx-auto max-w-3xl grid gap-3">
            {filtered.map((r) => (
              <RunbookCard key={r.id} runbook={r} onDelete={deleteRunbook} />
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
