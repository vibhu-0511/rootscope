"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { Check, ChevronsUpDown, Plus } from "lucide-react";

import { api } from "@/lib/api";
import { getStoredWorkspaceId, persistWorkspaceId } from "@/lib/auth";
import { cn } from "@/lib/utils";
import { Button } from "@/components/ui/button";

interface Workspace {
  id: string;
  name: string;
  slug: string;
  role: string | null;
}

export function WorkspaceSwitcher() {
  const router = useRouter();
  const [workspaces, setWorkspaces] = useState<Workspace[]>([]);
  const [activeId, setActiveId] = useState<string | null>(null);
  const [open, setOpen] = useState(false);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const { data } = await api.get<Workspace[]>("/api/workspaces");
        if (cancelled) return;
        setWorkspaces(data);
        const stored = getStoredWorkspaceId();
        const initial = data.find((w) => w.id === stored)?.id ?? data[0]?.id ?? null;
        if (initial) {
          setActiveId(initial);
          if (initial !== stored) persistWorkspaceId(initial);
        }
      } catch {
        // ignore — sidebar shouldn't crash on transient errors
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  function selectWorkspace(id: string) {
    persistWorkspaceId(id);
    setActiveId(id);
    setOpen(false);
    router.refresh();
  }

  const active = workspaces.find((w) => w.id === activeId);

  if (workspaces.length === 0) {
    return (
      <Button
        variant="outline"
        size="sm"
        className="w-full justify-start"
        onClick={() => router.push("/onboarding")}
      >
        <Plus className="mr-2 h-4 w-4" />
        Create workspace
      </Button>
    );
  }

  return (
    <div className="relative">
      <Button
        variant="outline"
        size="sm"
        className="w-full justify-between"
        onClick={() => setOpen((v) => !v)}
      >
        <span className="truncate">{active?.name ?? "Select workspace"}</span>
        <ChevronsUpDown className="ml-2 h-4 w-4 shrink-0 opacity-50" />
      </Button>
      {open ? (
        <div className="absolute z-10 mt-1 w-full rounded-md border bg-popover p-1 shadow-md">
          {workspaces.map((w) => (
            <button
              key={w.id}
              type="button"
              onClick={() => selectWorkspace(w.id)}
              className="flex w-full items-center gap-2 rounded-sm px-2 py-1.5 text-sm hover:bg-accent"
            >
              <Check
                className={cn(
                  "h-4 w-4",
                  w.id === activeId ? "opacity-100" : "opacity-0",
                )}
              />
              <span className="truncate">{w.name}</span>
              {w.role ? (
                <span className="ml-auto text-xs text-muted-foreground">{w.role}</span>
              ) : null}
            </button>
          ))}
          <button
            type="button"
            onClick={() => router.push("/onboarding")}
            className="flex w-full items-center gap-2 rounded-sm px-2 py-1.5 text-sm hover:bg-accent"
          >
            <Plus className="h-4 w-4" />
            Create workspace
          </button>
        </div>
      ) : null}
    </div>
  );
}
