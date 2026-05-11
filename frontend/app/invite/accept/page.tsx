"use client";

import { useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { CheckCircle2, Loader2, XCircle } from "lucide-react";
import { api } from "@/lib/api";

type State = "loading" | "success" | "error";

export default function AcceptInvitePage() {
  const router = useRouter();
  const params = useSearchParams();
  const token = params.get("token");
  const [state, setState] = useState<State>("loading");
  const [detail, setDetail] = useState("");
  const [workspaceId, setWorkspaceId] = useState<string | null>(null);

  useEffect(() => {
    if (!token) { setState("error"); setDetail("No invitation token in URL."); return; }
    (async () => {
      try {
        const res = await api.post<{ workspace_id: string; role: string }>(
          "/api/invitations/accept",
          { token },
        );
        setWorkspaceId(res.data.workspace_id);
        setState("success");
        // Redirect to dashboard after 2s
        setTimeout(() => router.push("/chat"), 2000);
      } catch (err: any) {
        setState("error");
        setDetail(err?.response?.data?.detail ?? "Failed to accept invitation.");
      }
    })();
  }, [token]);

  return (
    <div className="flex min-h-screen items-center justify-center bg-background p-4">
      <div className="w-full max-w-sm rounded-2xl border border-border bg-card p-8 text-center shadow-2xl">
        {state === "loading" && (
          <>
            <Loader2 className="mx-auto h-10 w-10 animate-spin text-primary" />
            <p className="mt-4 text-sm font-medium text-foreground">Accepting invitation…</p>
          </>
        )}
        {state === "success" && (
          <>
            <CheckCircle2 className="mx-auto h-10 w-10 text-green-400" />
            <p className="mt-4 text-sm font-semibold text-foreground">
              You've joined the workspace!
            </p>
            <p className="mt-1 text-xs text-muted-foreground">Redirecting to dashboard…</p>
          </>
        )}
        {state === "error" && (
          <>
            <XCircle className="mx-auto h-10 w-10 text-destructive" />
            <p className="mt-4 text-sm font-semibold text-foreground">Invitation failed</p>
            <p className="mt-1 text-xs text-muted-foreground">{detail}</p>
            <button
              onClick={() => router.push("/login")}
              className="mt-5 rounded-lg bg-primary/15 px-4 py-2 text-xs font-medium text-primary hover:bg-primary/25 transition-colors"
            >
              Go to login
            </button>
          </>
        )}
      </div>
    </div>
  );
}
