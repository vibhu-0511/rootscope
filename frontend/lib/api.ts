"use client";

import axios, { AxiosError } from "axios";

import { clearSession, getStoredWorkspaceId } from "./auth";

const baseURL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export const api = axios.create({
  baseURL,
  headers: { "Content-Type": "application/json" },
  // Send httpOnly cookies on every request (required for cookie-based auth)
  withCredentials: true,
});

api.interceptors.request.use((config) => {
  // No Authorization header — token is in httpOnly cookie automatically
  const workspaceId = getStoredWorkspaceId();
  if (workspaceId) {
    config.headers["X-Workspace-Id"] = workspaceId;
  }
  return config;
});

api.interceptors.response.use(
  (res) => res,
  async (err: AxiosError) => {
    if (err.response?.status === 401 && typeof window !== "undefined") {
      // Try refresh token rotation before forcing re-login
      const originalRequest = err.config as (typeof err.config) & { _retry?: boolean };
      if (!originalRequest._retry && !originalRequest.url?.includes("/auth/refresh")) {
        originalRequest._retry = true;
        try {
          await axios.post(`${baseURL}/api/auth/refresh`, {}, { withCredentials: true });
          return api(originalRequest);
        } catch {
          // Refresh failed — clear local state and redirect to login
        }
      }
      clearSession();
      if (!window.location.pathname.startsWith("/login")) {
        window.location.href = "/login";
      }
    }
    return Promise.reject(err);
  },
);

export function apiErrorMessage(err: unknown, fallback = "Something went wrong"): string {
  if (axios.isAxiosError(err)) {
    const detail = (err.response?.data as { detail?: string } | undefined)?.detail;
    if (typeof detail === "string") return detail;
    if (err.message) return err.message;
  }
  if (err instanceof Error) return err.message;
  return fallback;
}
