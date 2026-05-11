import type { Metadata } from "next";

import { Providers } from "@/components/shared/Providers";

import "./globals.css";

export const metadata: Metadata = {
  title: "RootScope",
  description: "Debug faster. Search Jira, Confluence, GitLab, and live logs in one query.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className="dark" suppressHydrationWarning>
      <body className="min-h-screen bg-background font-sans">
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}
