import type { Metadata } from "next";
import type { ReactNode } from "react";
import { ProbeProvider } from "@/components/ProbeProvider";
import "./globals.css";

export const metadata: Metadata = {
  title: "Probe — LLM Observability & Trace Inspector",
  description:
    "Inspect nested LLM traces, latency distributions, token usage, and cost across AI applications.",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <head>
        <link rel="preconnect" href="https://fonts.googleapis.com" />
        <link
          rel="preconnect"
          href="https://fonts.gstatic.com"
          crossOrigin="anonymous"
        />
        <link
          rel="stylesheet"
          href="https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;500;600&family=Plus+Jakarta+Sans:wght@400;500;600;700&display=swap"
        />
      </head>
      <body className="min-h-screen bg-[#F6F7F9] text-[#101828]">
        <ProbeProvider>{children}</ProbeProvider>
      </body>
    </html>
  );
}
