"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";

import { api } from "@/lib/api";
import { getStoredUser, getStoredWorkspaceId, persistWorkspaceId } from "@/lib/auth";
import { Sidebar } from "@/components/shared/Sidebar";

export default function DashboardLayout({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const [ready, setReady] = useState(false);

  useEffect(() => {
    // Auth check: /api/auth/me will fail with 401 if cookie is absent/expired
    (async () => {
      try {
        const { data } = await api.get<Array<{ id: string }>>("/api/workspaces");
        if (data.length === 0) {
          router.replace("/onboarding");
          return;
        }
        if (!getStoredWorkspaceId()) {
          persistWorkspaceId(data[0].id);
        }
        setReady(true);
      } catch {
        router.replace("/login");
      }
    })();
  }, [router]);

  if (!ready) {
    return (
      <div className="flex min-h-screen items-center justify-center text-sm text-muted-foreground">
        Loading…
      </div>
    );
  }

  return (
    <div className="flex h-screen">
      <Sidebar />
      <main className="flex-1 overflow-y-auto">{children}</main>
    </div>
  );
}
