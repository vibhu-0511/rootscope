"use client";

import { useState } from "react";
import { CheckCircle2, ExternalLink, Slack, Copy, Check } from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";

const SLASH_CMD_URL = `${process.env.NEXT_PUBLIC_API_URL ?? ""}/api/slack/command`;
const EVENTS_URL = `${process.env.NEXT_PUBLIC_API_URL ?? ""}/api/slack/events`;

function CopyField({ label, value }: { label: string; value: string }) {
  const [copied, setCopied] = useState(false);
  async function copy() {
    await navigator.clipboard.writeText(value);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  }
  return (
    <div>
      <p className="mb-1 text-xs text-muted-foreground">{label}</p>
      <div className="flex items-center gap-2 rounded-lg border border-border bg-secondary/30 px-3 py-2">
        <code className="flex-1 truncate font-mono text-xs text-foreground">{value}</code>
        <button
          onClick={copy}
          className="shrink-0 text-muted-foreground hover:text-foreground transition-colors"
        >
          {copied ? (
            <Check className="h-3.5 w-3.5 text-green-400" />
          ) : (
            <Copy className="h-3.5 w-3.5" />
          )}
        </button>
      </div>
    </div>
  );
}

const STEPS = [
  {
    n: 1,
    title: "Create Slack app",
    body: (
      <>
        Go to{" "}
        <a
          href="https://api.slack.com/apps"
          target="_blank"
          rel="noreferrer"
          className="text-primary underline underline-offset-2"
        >
          api.slack.com/apps
        </a>{" "}
        → <strong>Create New App</strong> → <em>From scratch</em>.
      </>
    ),
  },
  {
    n: 2,
    title: "Add slash command",
    body: (
      <>
        In your app settings go to <strong>Slash Commands</strong> → create{" "}
        <code className="rounded bg-secondary px-1 py-0.5 text-xs">/rootscope</code>.
        Set <em>Request URL</em> to the value below.
      </>
    ),
  },
  {
    n: 3,
    title: "Enable Event Subscriptions",
    body: (
      <>
        Go to <strong>Event Subscriptions</strong> → enable, set <em>Request URL</em> to the
        events URL below. Subscribe to <code className="rounded bg-secondary px-1 py-0.5 text-xs">app_mention</code> bot event.
      </>
    ),
  },
  {
    n: 4,
    title: "Copy signing secret",
    body: (
      <>
        Go to <strong>Basic Information</strong> → copy <em>Signing Secret</em>.
        Add it to your backend env as{" "}
        <code className="rounded bg-secondary px-1 py-0.5 text-xs">SLACK_SIGNING_SECRET</code>.
      </>
    ),
  },
  {
    n: 5,
    title: "Install app & copy bot token",
    body: (
      <>
        <strong>Install to Workspace</strong> → copy <em>Bot User OAuth Token</em> (starts with{" "}
        <code className="rounded bg-secondary px-1 py-0.5 text-xs">xoxb-</code>). Add as{" "}
        <code className="rounded bg-secondary px-1 py-0.5 text-xs">SLACK_BOT_TOKEN</code>.
      </>
    ),
  },
  {
    n: 6,
    title: "Link Slack workspace",
    body: (
      <>
        In <strong>RootScope → Settings → Workspace</strong> add your Slack Team ID
        (visible in your Slack URL after <code>/client/</code>) so queries route to the
        correct RootScope workspace.
      </>
    ),
  },
];

export default function SlackSettingsPage() {
  return (
    <div className="mx-auto max-w-2xl space-y-6 p-6">
      {/* Header */}
      <div className="flex items-center gap-3">
        <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-[#4A154B]/20">
          <Slack className="h-5 w-5 text-[#E01E5A]" />
        </div>
        <div>
          <h1 className="text-lg font-semibold">Slack Integration</h1>
          <p className="text-xs text-muted-foreground">
            Use <code>/rootscope</code> slash command or @mention to query RootScope from Slack.
          </p>
        </div>
        <Badge variant="info" className="ml-auto text-[10px]">Beta</Badge>
      </div>

      {/* Endpoint URLs */}
      <Card className="bg-card/60">
        <CardHeader className="pb-2">
          <CardTitle className="text-sm">Endpoint URLs</CardTitle>
        </CardHeader>
        <CardContent className="space-y-3">
          <CopyField label="Slash command Request URL" value={SLASH_CMD_URL} />
          <CopyField label="Event Subscriptions Request URL" value={EVENTS_URL} />
        </CardContent>
      </Card>

      {/* Setup guide */}
      <Card className="bg-card/60">
        <CardHeader className="pb-2">
          <CardTitle className="text-sm">Setup guide</CardTitle>
        </CardHeader>
        <CardContent>
          <ol className="space-y-4">
            {STEPS.map((step) => (
              <li key={step.n} className="flex gap-3">
                <span className="mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-primary/20 text-[10px] font-bold text-primary">
                  {step.n}
                </span>
                <div>
                  <p className="text-xs font-semibold text-foreground">{step.title}</p>
                  <p className="mt-0.5 text-xs text-muted-foreground leading-relaxed">
                    {step.body}
                  </p>
                </div>
              </li>
            ))}
          </ol>
        </CardContent>
      </Card>

      {/* Env vars needed */}
      <Card className="bg-card/60">
        <CardHeader className="pb-2">
          <CardTitle className="text-sm">Required env vars</CardTitle>
        </CardHeader>
        <CardContent>
          <div className="space-y-1.5 font-mono text-xs">
            {[
              ["SLACK_SIGNING_SECRET", "From Basic Information → Signing Secret"],
              ["SLACK_BOT_TOKEN", "Bot User OAuth Token (xoxb-…)"],
            ].map(([key, desc]) => (
              <div key={key} className="flex items-start gap-2">
                <code className="rounded bg-secondary px-1.5 py-0.5 text-primary">{key}</code>
                <span className="text-muted-foreground pt-0.5 text-[11px]">{desc}</span>
              </div>
            ))}
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
