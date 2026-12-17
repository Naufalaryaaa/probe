"use client";

import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import { ApiError, fetchHealth, fetchServerConfig, fetchTraces } from "@/lib/api";

export type DataMode = "live" | "demo";
export type ConnectionState = "checking" | "connected" | "offline" | "auth_required";

interface ProbeContextValue {
  ready: boolean;
  mode: DataMode;
  setMode: (mode: DataMode) => void;
  endpoint: string;
  apiKey: string;
  serverPublicDemo: boolean;
  connectionState: ConnectionState;
  connectionMessage: string | null;
  connectToLive: (nextEndpoint: string, nextApiKey: string) => Promise<boolean>;
  switchToDemo: () => void;
}

const SSR_FALLBACK_ENDPOINT = "http://localhost:8100";

function getDefaultEndpoint(): string {
  const configured = process.env.NEXT_PUBLIC_PROBE_API_URL?.trim().replace(/\/+$/, "");
  if (configured) {
    return configured;
  }
  if (typeof window !== "undefined") {
    const { hostname, port, origin } = window.location;
    if ((hostname === "localhost" || hostname === "127.0.0.1") && port === "3001") {
      return SSR_FALLBACK_ENDPOINT;
    }
    return origin.replace(/\/+$/, "");
  }
  return SSR_FALLBACK_ENDPOINT;
}

const STORAGE_ENDPOINT = "probe.endpoint";
const STORAGE_API_KEY = "probe.apiKey";
const STORAGE_MODE = "probe.mode";

const ProbeContext = createContext<ProbeContextValue | null>(null);

function isLocalEndpoint(url: string): boolean {
  return /^https?:\/\/(localhost|127\.0\.0\.1)(:\d+)?(\/|$)/i.test(url.trim());
}

export function ProbeProvider({ children }: { children: React.ReactNode }) {
  const [ready, setReady] = useState(false);
  const [mode, setModeState] = useState<DataMode>("live");
  const [endpoint, setEndpoint] = useState(
    process.env.NEXT_PUBLIC_PROBE_API_URL?.trim().replace(/\/+$/, "") || SSR_FALLBACK_ENDPOINT,
  );
  const [apiKey, setApiKey] = useState("");
  const [serverPublicDemo, setServerPublicDemo] = useState(false);
  const [connectionState, setConnectionState] = useState<ConnectionState>("checking");
  const [connectionMessage, setConnectionMessage] = useState<string | null>(null);

  const probeConnection = useCallback(
    async (
      targetEndpoint: string,
      targetKey: string,
      preferredMode: DataMode | null,
    ): Promise<boolean> => {
      const cleanEndpoint = targetEndpoint.trim().replace(/\/+$/, "") || getDefaultEndpoint();
      const cleanKey = targetKey.trim();
      setConnectionState("checking");
      setConnectionMessage(null);

      const healthy = await fetchHealth(cleanEndpoint);
      if (!healthy) {
        setConnectionState("offline");
        setServerPublicDemo(false);
        setConnectionMessage(`Probe API unreachable at ${cleanEndpoint}`);
        if (preferredMode !== "live") {
          setModeState("demo");
        }
        return false;
      }

      let publicDemo = false;
      try {
        const cfg = await fetchServerConfig(cleanEndpoint);
        publicDemo = Boolean(cfg.public_demo);
      } catch {
        publicDemo = false;
      }
      setServerPublicDemo(publicDemo);

      let effectiveKey = cleanKey;
      try {
        await fetchTraces(cleanEndpoint, effectiveKey, { limit: 1 });
        setEndpoint(cleanEndpoint);
        setApiKey(effectiveKey);
        setConnectionState("connected");
        setConnectionMessage(null);
        setModeState(preferredMode === "demo" ? "demo" : "live");
        return true;
      } catch (err) {
        if (err instanceof ApiError && err.status === 401 && !effectiveKey && isLocalEndpoint(cleanEndpoint)) {
          try {
            await fetchTraces(cleanEndpoint, "dev-key", { limit: 1 });
            effectiveKey = "dev-key";
            setEndpoint(cleanEndpoint);
            setApiKey(effectiveKey);
            setConnectionState("connected");
            setConnectionMessage(null);
            setModeState(preferredMode === "demo" ? "demo" : "live");
            localStorage.setItem(STORAGE_API_KEY, effectiveKey);
            return true;
          } catch {
            // fall through to auth_required
          }
        }
        setEndpoint(cleanEndpoint);
        setApiKey(effectiveKey);
        setConnectionState("auth_required");
        setConnectionMessage("Valid API key required to read from this Probe server.");
        if (preferredMode !== "live") {
          setModeState("demo");
        }
        return false;
      }
    },
    [],
  );

  useEffect(() => {
    const savedEndpoint = localStorage.getItem(STORAGE_ENDPOINT) || getDefaultEndpoint();
    const savedKey = localStorage.getItem(STORAGE_API_KEY) || "";
    const rawMode = localStorage.getItem(STORAGE_MODE);
    const preferredMode: DataMode | null =
      rawMode === "live" || rawMode === "demo" ? rawMode : null;

    setEndpoint(savedEndpoint);
    setApiKey(savedKey);

    void probeConnection(savedEndpoint, savedKey, preferredMode).finally(() => {
      setReady(true);
    });
  }, [probeConnection]);

  const setMode = useCallback((nextMode: DataMode) => {
    setModeState(nextMode);
    localStorage.setItem(STORAGE_MODE, nextMode);
  }, []);

  const connectToLive = useCallback(
    async (nextEndpoint: string, nextApiKey: string) => {
      const cleanEp = nextEndpoint.trim().replace(/\/+$/, "") || getDefaultEndpoint();
      const cleanKey = nextApiKey.trim();
      localStorage.setItem(STORAGE_ENDPOINT, cleanEp);
      localStorage.setItem(STORAGE_API_KEY, cleanKey);
      localStorage.setItem(STORAGE_MODE, "live");
      return probeConnection(cleanEp, cleanKey, "live");
    },
    [probeConnection],
  );

  const switchToDemo = useCallback(() => {
    setMode("demo");
  }, [setMode]);

  return (
    <ProbeContext.Provider
      value={{
        ready,
        mode,
        setMode,
        endpoint,
        apiKey,
        serverPublicDemo,
        connectionState,
        connectionMessage,
        connectToLive,
        switchToDemo,
      }}
    >
      {children}
    </ProbeContext.Provider>
  );
}

export function useProbe() {
  const ctx = useContext(ProbeContext);
  if (!ctx) {
    throw new Error("useProbe must be used within ProbeProvider");
  }
  return ctx;
}
