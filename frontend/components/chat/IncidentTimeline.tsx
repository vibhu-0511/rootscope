"use client";

import { useState } from "react";
import { ChevronDown } from "lucide-react";
import { cn } from "@/lib/utils";

export interface TimelineEvent {
  timestamp: string;
  event_type: string;
  icon: string;
  title: string;
  description: string;
  source_url?: string | null;
  actor?: string | null;
  severity: "info" | "warn" | "error" | "critical";
}

const SEVERITY_COLORS: Record<string, string> = {
  info: "border-border bg-secondary/30",
  warn: "border-yellow-500/40 bg-yellow-500/5",
  error: "border-red-500/40 bg-red-500/5",
  critical: "border-red-600/60 bg-red-600/10",
};

const SEVERITY_DOT: Record<string, string> = {
  info: "bg-muted-foreground",
  warn: "bg-yellow-400",
  error: "bg-red-400",
  critical: "bg-red-500 animate-pulse",
};

function TimelineRow({ event, isLast }: { event: TimelineEvent; isLast: boolean }) {
  const [expanded, setExpanded] = useState(false);
  const ts = new Date(event.timestamp);
  const dateStr = ts.toLocaleDateString(undefined, { month: "short", day: "numeric" });
  const timeStr = ts.toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit" });

  return (
    <div className="flex gap-3">
      {/* Timeline spine */}
      <div className="flex flex-col items-center">
        <div className={cn("mt-1 h-3 w-3 rounded-full shrink-0", SEVERITY_DOT[event.severity])} />
        {!isLast && <div className="mt-1 flex-1 w-px bg-border min-h-[24px]" />}
      </div>

      {/* Event card */}
      <div className={cn("mb-3 flex-1 min-w-0 rounded-lg border p-3", SEVERITY_COLORS[event.severity])}>
        <div className="flex items-start justify-between gap-2">
          <div className="flex-1 min-w-0">
            <div className="flex items-center gap-1.5 flex-wrap">
              <span className="text-base leading-none">{event.icon}</span>
              {event.source_url ? (
                <a
                  href={event.source_url}
                  target="_blank"
                  rel="noreferrer"
                  className="text-sm font-medium text-primary hover:underline truncate"
                >
                  {event.title}
                </a>
              ) : (
                <span className="text-sm font-medium truncate">{event.title}</span>
              )}
              {event.actor && (
                <span className="text-[10px] text-muted-foreground">by {event.actor}</span>
              )}
            </div>
            <div className="mt-1 text-[10px] text-muted-foreground">
              {dateStr} · {timeStr} UTC
            </div>
          </div>
          {event.description && (
            <button
              onClick={() => setExpanded(!expanded)}
              className="shrink-0 text-muted-foreground hover:text-foreground"
            >
              <ChevronDown className={cn("h-3.5 w-3.5 transition-transform", expanded && "rotate-180")} />
            </button>
          )}
        </div>
        {expanded && event.description && (
          <p className="mt-2 text-xs text-muted-foreground leading-relaxed">{event.description}</p>
        )}
      </div>
    </div>
  );
}

/**
 * Parses timeline text produced by format_timeline_text() or raw JSON events.
 * Accepts both formats:
 *   - JSON array of TimelineEvent objects
 *   - Plain text (displayed as-is with minimal styling)
 */
function parseTimeline(raw: string): TimelineEvent[] | null {
  try {
    const parsed = JSON.parse(raw);
    if (Array.isArray(parsed)) return parsed as TimelineEvent[];
  } catch {
    // Not JSON — caller handles as plain text
  }
  return null;
}

export function IncidentTimeline({ content }: { content: string }) {
  const events = parseTimeline(content);

  if (!events) {
    // Plain-text timeline from format_timeline_text()
    return (
      <div className="mt-3 rounded-xl border border-border bg-card/60 p-4">
        <p className="mb-2 text-xs font-semibold uppercase tracking-widest text-muted-foreground">
          Incident Timeline
        </p>
        <pre className="whitespace-pre-wrap text-xs text-muted-foreground leading-relaxed font-mono">
          {content}
        </pre>
      </div>
    );
  }

  if (events.length === 0) {
    return (
      <div className="mt-3 rounded-xl border border-border bg-card/60 p-4">
        <p className="text-xs text-muted-foreground">No timeline events found.</p>
      </div>
    );
  }

  return (
    <div className="mt-3 rounded-xl border border-border bg-card/60 p-4">
      <p className="mb-3 text-xs font-semibold uppercase tracking-widest text-muted-foreground">
        Incident Timeline · {events.length} events
      </p>
      <div>
        {events.map((ev, i) => (
          <TimelineRow key={i} event={ev} isLast={i === events.length - 1} />
        ))}
      </div>
    </div>
  );
}
