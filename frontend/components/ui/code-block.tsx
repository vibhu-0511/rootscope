"use client";

import { useState } from "react";
import { Check, Copy } from "lucide-react";
import { cn } from "@/lib/utils";

interface CodeBlockProps {
  code: string;
  language?: string;
  filename?: string;
  startLine?: number;
  className?: string;
}

// Language display names
const LANG_LABELS: Record<string, string> = {
  python: "Python",
  javascript: "JavaScript",
  typescript: "TypeScript",
  go: "Go",
  rust: "Rust",
  java: "Java",
  ruby: "Ruby",
  cpp: "C++",
  c: "C",
  csharp: "C#",
  bash: "Bash",
  sql: "SQL",
  yaml: "YAML",
  json: "JSON",
};

// Minimal syntax tokens without a heavy library
// (shiki can be added in Phase 20 polish; this is sufficient for now)
function TokenizedLine({ line }: { line: string }) {
  // Highlight line numbers (prefix "  42 | ")
  const lineNumMatch = line.match(/^(\s*\d+\s*\|\s*)(.*)/);
  if (lineNumMatch) {
    return (
      <span>
        <span className="text-muted-foreground/40 select-none">{lineNumMatch[1]}</span>
        <span>{lineNumMatch[2]}</span>
      </span>
    );
  }
  return <span>{line}</span>;
}

export function CodeBlock({
  code,
  language = "text",
  filename,
  startLine,
  className,
}: CodeBlockProps) {
  const [copied, setCopied] = useState(false);

  async function copyCode() {
    // Strip line-number prefixes before copying
    const clean = code
      .split("\n")
      .map((l) => l.replace(/^\s*\d+\s*\|\s*/, ""))
      .join("\n");
    await navigator.clipboard.writeText(clean);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  }

  const lines = code.split("\n");
  const langLabel = LANG_LABELS[language] ?? language;

  return (
    <div className={cn("rounded-xl overflow-hidden border border-border bg-[hsl(224_25%_5%)]", className)}>
      {/* Header bar */}
      <div className="flex items-center justify-between px-4 py-2 bg-secondary/30 border-b border-border">
        <div className="flex items-center gap-2">
          {filename && (
            <span className="font-mono text-xs text-muted-foreground">{filename}</span>
          )}
          {langLabel && (
            <span className="text-[10px] text-primary/70 bg-primary/10 rounded px-1.5 py-0.5">
              {langLabel}
            </span>
          )}
          {startLine && (
            <span className="text-[10px] text-muted-foreground">L{startLine}</span>
          )}
        </div>
        <button
          onClick={copyCode}
          className="flex items-center gap-1 text-[10px] text-muted-foreground hover:text-foreground transition-colors"
        >
          {copied ? (
            <><Check className="h-3 w-3 text-green-400" /><span className="text-green-400">Copied</span></>
          ) : (
            <><Copy className="h-3 w-3" />Copy</>
          )}
        </button>
      </div>

      {/* Code body */}
      <div className="overflow-x-auto">
        <pre className="px-4 py-3 text-xs leading-5 text-foreground/90 font-mono">
          {lines.map((line, i) => (
            <div
              key={i}
              className={cn(
                "px-1 rounded-sm",
                // Highlight ERROR / fatal lines
                line.toLowerCase().includes("error") || line.toLowerCase().includes("fatal")
                  ? "bg-destructive/10"
                  : undefined,
              )}
            >
              <TokenizedLine line={line} />
            </div>
          ))}
        </pre>
      </div>
    </div>
  );
}
