"use client";

import { useEffect, useState } from "react";
import {
  Crown,
  Loader2,
  Mail,
  MoreHorizontal,
  Plus,
  Shield,
  Trash2,
  User,
  UserPlus,
  X,
} from "lucide-react";
import { api } from "@/lib/api";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";

// ─── Types ───────────────────────────────────────────────────────────────────

interface Member {
  user_id: string;
  email: string;
  name: string | null;
  role: string;
  joined_at: string;
}

interface Invitation {
  id: string;
  email: string;
  role: string;
  expires_at: string;
  created_at: string;
  accepted: boolean;
}

// ─── Role badge ───────────────────────────────────────────────────────────────

const ROLE_ICON: Record<string, React.ReactNode> = {
  OWNER: <Crown className="h-3 w-3" />,
  ADMIN: <Shield className="h-3 w-3" />,
  MEMBER: <User className="h-3 w-3" />,
};

const ROLE_VARIANT: Record<string, "warning" | "info" | "secondary"> = {
  OWNER: "warning",
  ADMIN: "info",
  MEMBER: "secondary",
};

function RoleBadge({ role }: { role: string }) {
  return (
    <Badge variant={ROLE_VARIANT[role] ?? "secondary"} className="gap-1 text-[10px]">
      {ROLE_ICON[role]}
      {role}
    </Badge>
  );
}

// ─── Invite modal ─────────────────────────────────────────────────────────────

function InviteModal({ onClose, onSuccess }: { onClose: () => void; onSuccess: () => void }) {
  const [email, setEmail] = useState("");
  const [role, setRole] = useState("MEMBER");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setLoading(true);
    setError(null);
    try {
      await api.post("/api/invitations", { email, role });
      onSuccess();
      onClose();
    } catch (err: any) {
      setError(err?.response?.data?.detail ?? "Failed to send invitation");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4">
      <div className="w-full max-w-sm rounded-xl border border-border bg-card p-5 shadow-2xl">
        <div className="mb-4 flex items-center justify-between">
          <h3 className="text-sm font-semibold">Invite member</h3>
          <button onClick={onClose} className="text-muted-foreground hover:text-foreground">
            <X className="h-4 w-4" />
          </button>
        </div>
        <form onSubmit={submit} className="space-y-3">
          <div>
            <label className="mb-1 block text-xs text-muted-foreground">Email address</label>
            <input
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="colleague@company.com"
              className="w-full rounded-lg border border-border bg-secondary/30 px-3 py-2 text-sm text-foreground placeholder:text-muted-foreground focus:outline-none focus:ring-1 focus:ring-primary"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs text-muted-foreground">Role</label>
            <select
              value={role}
              onChange={(e) => setRole(e.target.value)}
              className="w-full rounded-lg border border-border bg-secondary/30 px-3 py-2 text-sm text-foreground focus:outline-none focus:ring-1 focus:ring-primary"
            >
              <option value="MEMBER">Member</option>
              <option value="ADMIN">Admin</option>
            </select>
          </div>
          {error && <p className="text-xs text-destructive">{error}</p>}
          <div className="flex justify-end gap-2 pt-1">
            <button
              type="button"
              onClick={onClose}
              className="rounded-lg border border-border px-3 py-1.5 text-xs text-muted-foreground hover:bg-secondary transition-colors"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={loading}
              className="flex items-center gap-1.5 rounded-lg bg-primary px-4 py-1.5 text-xs font-medium text-primary-foreground hover:bg-primary/90 transition-colors disabled:opacity-50"
            >
              {loading ? <Loader2 className="h-3 w-3 animate-spin" /> : <UserPlus className="h-3 w-3" />}
              Send invite
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

// ─── Main page ────────────────────────────────────────────────────────────────

export default function MembersPage() {
  const [members, setMembers] = useState<Member[]>([]);
  const [invitations, setInvitations] = useState<Invitation[]>([]);
  const [loading, setLoading] = useState(true);
  const [showInvite, setShowInvite] = useState(false);
  const [actionLoading, setActionLoading] = useState<string | null>(null);

  async function load() {
    setLoading(true);
    try {
      const [memRes, invRes] = await Promise.all([
        api.get<Member[]>("/api/invitations/members"),
        api.get<Invitation[]>("/api/invitations"),
      ]);
      setMembers(memRes.data);
      setInvitations(invRes.data);
    } catch { /* ignore */ } finally { setLoading(false); }
  }

  useEffect(() => { load(); }, []);

  async function updateRole(userId: string, role: string) {
    setActionLoading(userId);
    try {
      await api.patch(`/api/invitations/members/${userId}/role`, { role });
      await load();
    } finally { setActionLoading(null); }
  }

  async function removeMember(userId: string) {
    if (!confirm("Remove this member from the workspace?")) return;
    setActionLoading(userId);
    try {
      await api.delete(`/api/invitations/members/${userId}`);
      await load();
    } finally { setActionLoading(null); }
  }

  async function revokeInvite(id: string) {
    setActionLoading(id);
    try {
      await api.delete(`/api/invitations/${id}`);
      await load();
    } finally { setActionLoading(null); }
  }

  return (
    <div className="mx-auto max-w-2xl space-y-6 p-6">
      {showInvite && (
        <InviteModal onClose={() => setShowInvite(false)} onSuccess={load} />
      )}

      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-lg font-semibold">Members</h1>
          <p className="text-xs text-muted-foreground">Manage workspace access and roles.</p>
        </div>
        <button
          onClick={() => setShowInvite(true)}
          className="flex items-center gap-1.5 rounded-lg bg-primary/15 px-3 py-1.5 text-xs font-medium text-primary hover:bg-primary/25 transition-colors"
        >
          <Plus className="h-3.5 w-3.5" />
          Invite
        </button>
      </div>

      {loading ? (
        <div className="flex justify-center py-10">
          <Loader2 className="h-5 w-5 animate-spin text-muted-foreground" />
        </div>
      ) : (
        <>
          {/* Current members */}
          <Card className="bg-card/60">
            <CardHeader className="pb-2">
              <CardTitle className="text-sm">
                Members
                <span className="ml-2 text-xs font-normal text-muted-foreground">
                  ({members.length})
                </span>
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-2 p-4 pt-0">
              {members.map((m) => (
                <div
                  key={m.user_id}
                  className="flex items-center gap-3 rounded-lg border border-border bg-secondary/20 px-3 py-2.5"
                >
                  {/* Avatar */}
                  <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-primary/20 text-[11px] font-bold text-primary">
                    {(m.name ?? m.email).slice(0, 2).toUpperCase()}
                  </div>
                  <div className="flex-1 min-w-0">
                    {m.name && (
                      <p className="truncate text-xs font-medium text-foreground">{m.name}</p>
                    )}
                    <p className="truncate text-[11px] text-muted-foreground">{m.email}</p>
                  </div>

                  {/* Role selector */}
                  {m.role !== "OWNER" ? (
                    <select
                      value={m.role}
                      disabled={!!actionLoading}
                      onChange={(e) => updateRole(m.user_id, e.target.value)}
                      className="rounded border border-border bg-secondary/40 px-2 py-1 text-[11px] text-foreground focus:outline-none"
                    >
                      <option value="MEMBER">Member</option>
                      <option value="ADMIN">Admin</option>
                    </select>
                  ) : (
                    <RoleBadge role={m.role} />
                  )}

                  {/* Remove */}
                  {m.role !== "OWNER" && (
                    <button
                      onClick={() => removeMember(m.user_id)}
                      disabled={!!actionLoading}
                      className="text-muted-foreground hover:text-destructive transition-colors disabled:opacity-40"
                      title="Remove member"
                    >
                      {actionLoading === m.user_id ? (
                        <Loader2 className="h-3.5 w-3.5 animate-spin" />
                      ) : (
                        <Trash2 className="h-3.5 w-3.5" />
                      )}
                    </button>
                  )}
                </div>
              ))}
            </CardContent>
          </Card>

          {/* Pending invitations */}
          {invitations.length > 0 && (
            <Card className="bg-card/60">
              <CardHeader className="pb-2">
                <CardTitle className="text-sm">
                  Pending invitations
                  <span className="ml-2 text-xs font-normal text-muted-foreground">
                    ({invitations.length})
                  </span>
                </CardTitle>
              </CardHeader>
              <CardContent className="space-y-2 p-4 pt-0">
                {invitations.map((inv) => (
                  <div
                    key={inv.id}
                    className="flex items-center gap-3 rounded-lg border border-border border-dashed bg-secondary/10 px-3 py-2.5"
                  >
                    <Mail className="h-4 w-4 shrink-0 text-muted-foreground" />
                    <div className="flex-1 min-w-0">
                      <p className="truncate text-xs text-foreground">{inv.email}</p>
                      <p className="text-[10px] text-muted-foreground">
                        Expires {new Date(inv.expires_at).toLocaleDateString()}
                      </p>
                    </div>
                    <Badge variant="secondary" className="text-[10px]">
                      {inv.role}
                    </Badge>
                    <button
                      onClick={() => revokeInvite(inv.id)}
                      disabled={!!actionLoading}
                      className="text-muted-foreground hover:text-destructive transition-colors disabled:opacity-40"
                      title="Revoke invitation"
                    >
                      {actionLoading === inv.id ? (
                        <Loader2 className="h-3.5 w-3.5 animate-spin" />
                      ) : (
                        <X className="h-3.5 w-3.5" />
                      )}
                    </button>
                  </div>
                ))}
              </CardContent>
            </Card>
          )}
        </>
      )}
    </div>
  );
}
