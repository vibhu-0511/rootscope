"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  Activity,
  BarChart3,
  Bot,
  Database,
  Key,
  Layers,
  LogOut,
  MessageSquare,
  PlayCircle,
  ScrollText,
  Settings,
  Slack,
  Users,
} from "lucide-react";

import { cn } from "@/lib/utils";
import { api } from "@/lib/api";
import { clearSession, getStoredUser } from "@/lib/auth";
import { WorkspaceSwitcher } from "./WorkspaceSwitcher";

interface NavItem {
  href: string;
  label: string;
  icon: React.ComponentType<{ className?: string }>;
  badge?: string;
}

const NAV_MAIN: NavItem[] = [
  { href: "/chat", label: "Chat", icon: MessageSquare },
  { href: "/runbooks", label: "Runbooks", icon: PlayCircle },
  { href: "/clusters", label: "Recurring Issues", icon: Layers },
  { href: "/analytics", label: "Analytics", icon: BarChart3 },
];

const NAV_SETTINGS: NavItem[] = [
  { href: "/settings/data-sources", label: "Data sources", icon: Database },
  { href: "/settings/log-streams", label: "Log streams", icon: Activity },
  { href: "/settings/slack", label: "Slack", icon: Slack },
  { href: "/settings/members", label: "Members", icon: Users },
  { href: "/settings/api-keys", label: "API keys", icon: Key },
  { href: "/settings/workspace", label: "Workspace", icon: Settings },
  { href: "/traces", label: "Traces", icon: ScrollText },
];

function NavLink({ item, active }: { item: NavItem; active: boolean }) {
  return (
    <Link
      href={item.href}
      className={cn(
        "group flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition-all duration-150",
        active
          ? "nav-active text-primary"
          : "text-muted-foreground hover:bg-secondary/60 hover:text-foreground",
      )}
    >
      <item.icon
        className={cn(
          "h-4 w-4 transition-colors",
          active ? "text-primary" : "text-muted-foreground group-hover:text-foreground",
        )}
      />
      <span className="flex-1">{item.label}</span>
      {item.badge && (
        <span className="rounded-full bg-primary/20 px-1.5 py-0.5 text-[10px] font-semibold text-primary">
          {item.badge}
        </span>
      )}
    </Link>
  );
}

function NavSection({ label, items, pathname }: { label: string; items: NavItem[]; pathname: string }) {
  return (
    <div className="space-y-0.5">
      <p className="px-3 pb-1 pt-2 text-[10px] font-semibold uppercase tracking-widest text-muted-foreground/60">
        {label}
      </p>
      {items.map((item) => {
        const active = pathname === item.href || pathname.startsWith(`${item.href}/`);
        return <NavLink key={item.href} item={item} active={active} />;
      })}
    </div>
  );
}

export function Sidebar() {
  const pathname = usePathname();
  const router = useRouter();
  const user = getStoredUser();

  async function logout() {
    try {
      await api.post("/api/auth/logout");
    } catch { /* ignore */ }
    clearSession();
    router.push("/login");
  }

  const initials = user?.name
    ? user.name.split(" ").map((n: string) => n[0]).join("").toUpperCase().slice(0, 2)
    : user?.email?.slice(0, 2).toUpperCase() ?? "??";

  return (
    <aside
      className="flex h-screen w-64 flex-col"
      style={{ background: "hsl(var(--sidebar-bg))", borderRight: "1px solid hsl(var(--sidebar-border))" }}
    >
      {/* Logo */}
      <div className="flex items-center gap-2.5 px-4 py-5" style={{ borderBottom: "1px solid hsl(var(--sidebar-border))" }}>
        <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-primary/20">
          <Bot className="h-4 w-4 text-primary" />
        </div>
        <div>
          <span className="gradient-text text-base font-bold tracking-tight">RootScope</span>
          <p className="text-[10px] text-muted-foreground leading-none mt-0.5">AI Debug Copilot</p>
        </div>
      </div>

      {/* Workspace switcher */}
      <div className="px-3 py-2" style={{ borderBottom: "1px solid hsl(var(--sidebar-border))" }}>
        <WorkspaceSwitcher />
      </div>

      {/* Nav */}
      <nav className="flex-1 space-y-3 overflow-y-auto px-2 py-3">
        <NavSection label="Workspace" items={NAV_MAIN} pathname={pathname} />
        <NavSection label="Configure" items={NAV_SETTINGS} pathname={pathname} />
      </nav>

      {/* User footer */}
      <div
        className="px-3 py-3"
        style={{ borderTop: "1px solid hsl(var(--sidebar-border))" }}
      >
        <div className="flex items-center gap-3 rounded-lg px-2 py-2 hover:bg-secondary/40 transition-colors">
          {/* Avatar */}
          <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-primary/25 text-[11px] font-bold text-primary">
            {initials}
          </div>
          <div className="flex-1 min-w-0">
            {user?.name && (
              <p className="truncate text-xs font-medium text-foreground">{user.name}</p>
            )}
            <p className="truncate text-[11px] text-muted-foreground">{user?.email ?? "Signed in"}</p>
          </div>
          <button
            onClick={logout}
            title="Sign out"
            className="rounded p-1 text-muted-foreground hover:text-destructive transition-colors"
          >
            <LogOut className="h-3.5 w-3.5" />
          </button>
        </div>
      </div>
    </aside>
  );
}
