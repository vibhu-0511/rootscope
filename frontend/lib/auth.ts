"use client";

// Access token lives in httpOnly cookie (set by backend, never readable by JS).
// We only store non-sensitive session state in localStorage.

const USER_KEY = "rootscope.user";
const WORKSPACE_KEY = "rootscope.workspaceId";

export interface SessionUser {
  id: string;
  email: string;
  name: string | null;
}

export function getStoredUser(): SessionUser | null {
  if (typeof window === "undefined") return null;
  const raw = window.localStorage.getItem(USER_KEY);
  if (!raw) return null;
  try {
    return JSON.parse(raw) as SessionUser;
  } catch {
    return null;
  }
}

export function getStoredWorkspaceId(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem(WORKSPACE_KEY);
}

export function persistUser(user: SessionUser): void {
  window.localStorage.setItem(USER_KEY, JSON.stringify(user));
}

export function persistWorkspaceId(workspaceId: string): void {
  window.localStorage.setItem(WORKSPACE_KEY, workspaceId);
}

export function clearSession(): void {
  if (typeof window === "undefined") return;
  // Token cookie is cleared server-side via POST /api/auth/logout
  window.localStorage.removeItem(USER_KEY);
  window.localStorage.removeItem(WORKSPACE_KEY);
}
