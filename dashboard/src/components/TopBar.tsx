"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { Check, Plug, SlidersHorizontal, X } from "lucide-react";
import { useProbe } from "./ProbeProvider";

export function TopBar() {
  const pathname = usePathname();
  const {
    mode,
    setMode,
    endpoint,
    apiKey,
    serverPublicDemo,
    connectionState,
    connectionMessage,
    connectToLive,
    switchToDemo,
  } = useProbe();

  const [open, setOpen] = useState(false);
  const [draftEndpoint, setDraftEndpoint] = useState(endpoint);
  const [draftKey, setDraftKey] = useState(apiKey);
  const [testing, setTesting] = useState(false);
  const [feedback, setFeedback] = useState<string | null>(null);

  useEffect(() => {
    setDraftEndpoint(endpoint);
    setDraftKey(apiKey);
  }, [endpoint, apiKey]);

  async function handleSave(e: React.FormEvent) {
    e.preventDefault();
    setTesting(true);
    setFeedback(null);
    const ok = await connectToLive(draftEndpoint, draftKey);
    setTesting(false);
    if (ok) {
      setFeedback("Connected to Probe API");
      setTimeout(() => {
        setOpen(false);
        setFeedback(null);
      }, 600);
    } else {
      setFeedback(connectionMessage || "Could not connect to server");
    }
  }

  const isLive = mode === "live";
  const statusDot =
    isLive && connectionState === "connected"
      ? "bg-[#0D9488]"
      : isLive
        ? "bg-[#DC2626]"
        : "bg-[#B45309]";

  const statusText = isLive
    ? connectionState === "connected"
      ? serverPublicDemo && !apiKey
        ? "Live read-only"
        : "Live API"
      : connectionState === "checking"
        ? "Connecting"
        : "Live offline"
    : "Guest demo";

  const onTraces = pathname === "/" || pathname.startsWith("/traces");
  const onEvals = pathname.startsWith("/evals");

  return (
    <header className="sticky top-0 z-30 h-12 border-b border-[#DCE1EA] bg-white">
      <div className="mx-auto flex h-full max-w-[1320px] items-center justify-between px-4 sm:px-6">
        <div className="flex items-center gap-6">
          <Link
            href="/"
            className="flex items-center gap-2.5 text-[#101828] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#1D4ED8]"
          >
            <svg
              width="20"
              height="20"
              viewBox="0 0 20 20"
              fill="none"
              aria-hidden="true"
            >
              <rect
                x="1"
                y="1"
                width="18"
                height="18"
                rx="4"
                stroke="#101828"
                strokeWidth="1.5"
              />
              <rect x="4.5" y="5" width="7" height="2" rx="1" fill="#1D4ED8" />
              <rect x="7.5" y="9" width="8" height="2" rx="1" fill="#6D28D9" />
              <rect x="4.5" y="13" width="5" height="2" rx="1" fill="#0D9488" />
            </svg>
            <span className="text-[15px] font-semibold tracking-tight">Probe</span>
          </Link>

          <nav className="flex items-center gap-1 text-[13px]">
            <Link
              href="/"
              className={`rounded px-2.5 py-1 font-medium transition-colors focus-visible:outline focus-visible:outline-2 focus-visible:outline-[#1D4ED8] ${
                onTraces
                  ? "bg-[#F6F7F9] text-[#101828] ring-1 ring-[#DCE1EA]"
                  : "text-[#475467] hover:text-[#101828]"
              }`}
            >
              Traces
            </Link>
            <Link
              href="/evals"
              className={`rounded px-2.5 py-1 font-medium transition-colors focus-visible:outline focus-visible:outline-2 focus-visible:outline-[#1D4ED8] ${
                onEvals
                  ? "bg-[#F6F7F9] text-[#101828] ring-1 ring-[#DCE1EA]"
                  : "text-[#475467] hover:text-[#101828]"
              }`}
            >
              Evals
            </Link>
          </nav>
        </div>

        <div className="relative flex items-center gap-2.5">
          <div className="flex items-center rounded-md border border-[#DCE1EA] bg-[#F6F7F9] p-0.5 text-[12px]">
            <button
              type="button"
              onClick={() => setMode("live")}
              className={`flex items-center gap-1.5 rounded px-2.5 py-1 font-medium transition-colors focus-visible:outline focus-visible:outline-2 focus-visible:outline-[#1D4ED8] ${
                isLive
                  ? "bg-white text-[#101828] ring-1 ring-[#DCE1EA]"
                  : "text-[#475467] hover:text-[#101828]"
              }`}
            >
              <span className={`h-1.5 w-1.5 rounded-full ${isLive ? statusDot : "bg-[#98A2B3]"}`} />
              Live
            </button>
            <button
              type="button"
              onClick={switchToDemo}
              className={`rounded px-2.5 py-1 font-medium transition-colors focus-visible:outline focus-visible:outline-2 focus-visible:outline-[#1D4ED8] ${
                !isLive
                  ? "bg-white text-[#101828] ring-1 ring-[#DCE1EA]"
                  : "text-[#475467] hover:text-[#101828]"
              }`}
            >
              Guest demo
            </button>
          </div>

          <span className="hidden items-center gap-1.5 rounded border border-[#DCE1EA] bg-[#F6F7F9] px-2 py-1 font-mono text-[11px] text-[#475467] md:inline-flex">
            <span className={`h-1.5 w-1.5 rounded-full ${statusDot}`} />
            {statusText}
          </span>

          <button
            type="button"
            onClick={() => setOpen((v) => !v)}
            aria-expanded={open}
            aria-label="Connection settings"
            className="inline-flex h-8 items-center gap-1.5 rounded-md border border-[#DCE1EA] bg-white px-2.5 text-[12px] font-medium text-[#101828] hover:bg-[#F6F7F9] focus-visible:outline focus-visible:outline-2 focus-visible:outline-[#1D4ED8]"
          >
            <SlidersHorizontal className="h-3.5 w-3.5 text-[#475467]" />
            <span className="hidden sm:inline">Connect</span>
          </button>

          {open && (
            <div className="absolute right-0 top-10 z-50 w-80 rounded-lg border border-[#DCE1EA] bg-white p-4 shadow-lg">
              <div className="mb-3 flex items-center justify-between">
                <div className="flex items-center gap-2 text-[13px] font-semibold text-[#101828]">
                  <Plug className="h-3.5 w-3.5 text-[#1D4ED8]" />
                  Probe server connection
                </div>
                <button
                  type="button"
                  onClick={() => setOpen(false)}
                  aria-label="Close connection settings"
                  className="rounded p-1 text-[#667085] hover:bg-[#F6F7F9] hover:text-[#101828]"
                >
                  <X className="h-3.5 w-3.5" />
                </button>
              </div>

              <form onSubmit={handleSave} className="space-y-3">
                <div>
                  <label
                    htmlFor="probe-endpoint"
                    className="mb-1 block text-[12px] font-medium text-[#475467]"
                  >
                    Server URL
                  </label>
                  <input
                    id="probe-endpoint"
                    type="url"
                    value={draftEndpoint}
                    onChange={(e) => setDraftEndpoint(e.target.value)}
                    placeholder="http://localhost:8100"
                    className="w-full rounded border border-[#DCE1EA] bg-[#F6F7F9] px-2.5 py-1.5 font-mono text-[12px] text-[#101828] focus:border-[#1D4ED8] focus:bg-white focus:outline-none"
                    required
                  />
                </div>

                <div>
                  <label
                    htmlFor="probe-apikey"
                    className="mb-1 block text-[12px] font-medium text-[#475467]"
                  >
                    API key (leave blank for public demo)
                  </label>
                  <input
                    id="probe-apikey"
                    type="password"
                    value={draftKey}
                    onChange={(e) => setDraftKey(e.target.value)}
                    placeholder="dev-key"
                    className="w-full rounded border border-[#DCE1EA] bg-[#F6F7F9] px-2.5 py-1.5 font-mono text-[12px] text-[#101828] focus:border-[#1D4ED8] focus:bg-white focus:outline-none"
                  />
                </div>

                {(feedback || connectionMessage) && (
                  <p
                    className={`text-[12px] ${
                      feedback === "Connected to Probe API"
                        ? "text-[#0D9488]"
                        : "text-[#DC2626]"
                    }`}
                  >
                    {feedback || connectionMessage}
                  </p>
                )}

                <div className="flex items-center justify-between pt-1">
                  <button
                    type="button"
                    onClick={() => {
                      switchToDemo();
                      setOpen(false);
                    }}
                    className="text-[12px] font-medium text-[#475467] hover:text-[#101828]"
                  >
                    Use guest demo
                  </button>
                  <button
                    type="submit"
                    disabled={testing}
                    className="inline-flex items-center gap-1.5 rounded bg-[#1D4ED8] px-3 py-1.5 text-[12px] font-medium text-white hover:bg-[#1E40AF] disabled:opacity-60"
                  >
                    <Check className="h-3.5 w-3.5" />
                    {testing ? "Testing..." : "Test and save"}
                  </button>
                </div>
              </form>
            </div>
          )}
        </div>
      </div>
    </header>
  );
}
