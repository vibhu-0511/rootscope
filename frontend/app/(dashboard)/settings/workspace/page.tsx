"use client";

import { useEffect, useState } from "react";

import { api, apiErrorMessage } from "@/lib/api";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";

interface Workspace {
  id: string;
  name: string;
  slug: string;
  owner_email: string;
  created_at: string;
  role: string | null;
}

interface Member {
  user_id: string;
  email: string;
  name: string | null;
  role: string;
  created_at: string;
}

export default function WorkspaceSettingsPage() {
  const [workspace, setWorkspace] = useState<Workspace | null>(null);
  const [members, setMembers] = useState<Member[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    (async () => {
      try {
        const { data: ws } = await api.get<Workspace>("/api/workspaces/current/info");
        setWorkspace(ws);
        const { data: m } = await api.get<Member[]>(`/api/workspaces/${ws.id}/members`);
        setMembers(m);
      } catch (err) {
        setError(apiErrorMessage(err, "Failed to load workspace"));
      }
    })();
  }, []);

  return (
    <div className="space-y-6 p-8">
      <div>
        <h1 className="text-2xl font-semibold">Workspace settings</h1>
        <p className="text-sm text-muted-foreground">
          Manage workspace metadata and members.
        </p>
      </div>

      {error ? <p className="text-sm text-destructive">{error}</p> : null}

      {workspace ? (
        <Card>
          <CardHeader>
            <CardTitle>{workspace.name}</CardTitle>
            <CardDescription>
              Slug: <code className="rounded bg-muted px-1.5 py-0.5">{workspace.slug}</code>
              {workspace.role ? ` · Your role: ${workspace.role}` : null}
            </CardDescription>
          </CardHeader>
          <CardContent>
            <div className="text-sm text-muted-foreground">
              Owner: {workspace.owner_email}
            </div>
          </CardContent>
        </Card>
      ) : null}

      <Card>
        <CardHeader>
          <CardTitle>Members</CardTitle>
          <CardDescription>
            Invite-by-email lands in Phase 18. For now, members are anyone bound to this
            workspace.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <ul className="space-y-2 text-sm">
            {members.map((m) => (
              <li key={m.user_id} className="flex justify-between border-b pb-2 last:border-0">
                <span>
                  {m.name ?? m.email}
                  <span className="ml-2 text-xs text-muted-foreground">{m.email}</span>
                </span>
                <span className="text-xs text-muted-foreground">{m.role}</span>
              </li>
            ))}
          </ul>
        </CardContent>
      </Card>
    </div>
  );
}
