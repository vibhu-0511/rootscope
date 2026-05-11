"use client";

import { useState } from "react";
import { Eye, EyeOff, Save } from "lucide-react";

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

interface ProviderField {
  key: string;
  label: string;
  placeholder: string;
  docUrl: string;
}

const LLM_PROVIDERS: ProviderField[] = [
  { key: "ollama", label: "Ollama (free local)", placeholder: "No key required", docUrl: "https://ollama.com" },
  { key: "groq", label: "Groq (free tier)", placeholder: "gsk_…", docUrl: "https://console.groq.com" },
  { key: "anthropic", label: "Anthropic Claude", placeholder: "sk-ant-…", docUrl: "https://console.anthropic.com" },
  { key: "openai", label: "OpenAI GPT-4", placeholder: "sk-…", docUrl: "https://platform.openai.com" },
];

const EMBED_PROVIDERS: ProviderField[] = [
  { key: "bge_m3", label: "BGE-M3 (free local)", placeholder: "No key required", docUrl: "https://huggingface.co/BAAI/bge-m3" },
  { key: "openai", label: "OpenAI Embeddings", placeholder: "sk-…", docUrl: "https://platform.openai.com" },
  { key: "voyage", label: "Voyage AI", placeholder: "pa-…", docUrl: "https://www.voyageai.com" },
];

const RERANKER_PROVIDERS: ProviderField[] = [
  { key: "bge_reranker", label: "BGE-Reranker (free local)", placeholder: "No key required", docUrl: "https://huggingface.co/BAAI/bge-reranker-v2-m3" },
  { key: "cohere", label: "Cohere Rerank", placeholder: "…", docUrl: "https://cohere.com" },
  { key: "jina", label: "Jina Reranker", placeholder: "jina_…", docUrl: "https://jina.ai" },
];

function ApiKeyField({ field }: { field: ProviderField }) {
  const [value, setValue] = useState("");
  const [show, setShow] = useState(false);
  const noKey = field.key === "ollama" || field.key === "bge_m3" || field.key === "bge_reranker";

  return (
    <div className="space-y-1">
      <Label className="text-xs">{field.label}</Label>
      {noKey ? (
        <p className="text-xs text-muted-foreground py-2">No API key required — runs locally.</p>
      ) : (
        <div className="flex gap-2">
          <div className="relative flex-1">
            <Input
              type={show ? "text" : "password"}
              value={value}
              onChange={(e) => setValue(e.target.value)}
              placeholder={field.placeholder}
              className="pr-9"
            />
            <button
              type="button"
              onClick={() => setShow(!show)}
              className="absolute right-2 top-1/2 -translate-y-1/2 text-muted-foreground"
            >
              {show ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
            </button>
          </div>
          <a
            href={field.docUrl}
            target="_blank"
            rel="noreferrer"
            className="text-xs text-primary underline-offset-2 hover:underline self-center whitespace-nowrap"
          >
            Get key →
          </a>
        </div>
      )}
    </div>
  );
}

export default function ApiKeysPage() {
  const [llmProvider, setLlmProvider] = useState("ollama");
  const [embedProvider, setEmbedProvider] = useState("bge_m3");
  const [rerankerProvider, setRerankerProvider] = useState("bge_reranker");
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function onSave(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setSaving(true);
    try {
      await api.patch("/api/workspaces/current/providers", {
        llm_provider: llmProvider,
        embedding_provider: embedProvider,
        reranker_provider: rerankerProvider,
      });
      setSaved(true);
      setTimeout(() => setSaved(false), 3000);
    } catch (err) {
      setError(apiErrorMessage(err, "Failed to save settings"));
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="p-6 space-y-6 max-w-2xl">
      <div>
        <h1 className="text-2xl font-semibold">API Keys & Providers</h1>
        <p className="text-sm text-muted-foreground mt-1">
          All keys are encrypted with AES-256 (Fernet) before storage. Free local models work with zero configuration.
        </p>
      </div>

      <form onSubmit={onSave} className="space-y-6">
        <Card>
          <CardHeader className="pb-3">
            <CardTitle className="text-base">LLM Provider</CardTitle>
            <CardDescription>Used for query answering and contextual enrichment.</CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="space-y-2">
              <Label>Provider</Label>
              <Select value={llmProvider} onValueChange={setLlmProvider}>
                <SelectTrigger><SelectValue /></SelectTrigger>
                <SelectContent>
                  {LLM_PROVIDERS.map((p) => (
                    <SelectItem key={p.key} value={p.key}>{p.label}</SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            {LLM_PROVIDERS.filter((p) => p.key === llmProvider).map((f) => (
              <ApiKeyField key={f.key} field={f} />
            ))}
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="pb-3">
            <CardTitle className="text-base">Embedding Provider</CardTitle>
            <CardDescription>Used at ingestion time to index documents.</CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="space-y-2">
              <Label>Provider</Label>
              <Select value={embedProvider} onValueChange={setEmbedProvider}>
                <SelectTrigger><SelectValue /></SelectTrigger>
                <SelectContent>
                  {EMBED_PROVIDERS.map((p) => (
                    <SelectItem key={p.key} value={p.key}>{p.label}</SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            {EMBED_PROVIDERS.filter((p) => p.key === embedProvider).map((f) => (
              <ApiKeyField key={f.key} field={f} />
            ))}
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="pb-3">
            <CardTitle className="text-base">Reranker</CardTitle>
            <CardDescription>Cross-encoder reranking after hybrid retrieval.</CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="space-y-2">
              <Label>Provider</Label>
              <Select value={rerankerProvider} onValueChange={setRerankerProvider}>
                <SelectTrigger><SelectValue /></SelectTrigger>
                <SelectContent>
                  {RERANKER_PROVIDERS.map((p) => (
                    <SelectItem key={p.key} value={p.key}>{p.label}</SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            {RERANKER_PROVIDERS.filter((p) => p.key === rerankerProvider).map((f) => (
              <ApiKeyField key={f.key} field={f} />
            ))}
          </CardContent>
        </Card>

        {error && <p className="text-sm text-destructive">{error}</p>}
        <Button type="submit" disabled={saving}>
          <Save className="mr-2 h-4 w-4" />
          {saving ? "Saving…" : saved ? "Saved ✓" : "Save settings"}
        </Button>
      </form>
    </div>
  );
}
