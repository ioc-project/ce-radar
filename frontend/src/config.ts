/** Settings written by the container at start (public/runtime-config.js, IOCCE_UI_*). */
interface RuntimeConfig {
  scopeApiUrl?: string;
  mgmtApiUrl?: string;
  storeNamespace?: string;
  ceName?: string;
  pollIntervalSeconds?: string;
}

declare global {
  interface Window {
    __RADAR_CONFIG__?: RuntimeConfig;
  }
}

const runtime: RuntimeConfig =
  (typeof window !== "undefined" && window.__RADAR_CONFIG__) || {};

/** The first non-empty value: the container's setting, then the build's (VITE_*). */
function pick(...values: (string | undefined)[]): string | undefined {
  return values.map((value) => value?.trim()).find((value) => value);
}

/** A URL without the trailing slash, so paths can be appended to it. */
function base(url: string | undefined, fallback: string): string {
  return (url || fallback).replace(/\/+$/, "");
}

function seconds(value: string | undefined, fallback: number): number {
  const parsed = Number(value);
  return Number.isFinite(parsed) && parsed > 0 ? parsed : fallback;
}

/** The cognition store (SCOPE API) the detector's results are read from. */
export const SCOPE_API_URL = base(
  pick(runtime.scopeApiUrl, import.meta.env.VITE_SCOPE_API_URL),
  "http://localhost:8081",
);

/** The CF management API the application is read from. */
export const MGMT_API_URL = base(
  pick(runtime.mgmtApiUrl, import.meta.env.VITE_MGMT_API_URL),
  "http://localhost:9000/api",
);

/** The CE's store namespaces are this prefix plus `.output` and `.history`. */
export const STORE_NAMESPACE =
  pick(runtime.storeNamespace, import.meta.env.VITE_STORE_NAMESPACE) ||
  "ioc.ce.radar";

/** Our cognition engine's name in the management plane; the application is
    the multi-agent system it is attached to. */
export const CE_NAME =
  pick(runtime.ceName, import.meta.env.VITE_CE_NAME) || "ioc-radar";

/** How often the application, the sessions and an open detection history are read again. */
export const POLL_INTERVAL_MS =
  seconds(
    pick(runtime.pollIntervalSeconds, import.meta.env.VITE_POLL_INTERVAL_SECONDS),
    10,
  ) * 1000;

/** The version in package.json this build is from (the image's release tag). */
export const APP_VERSION: string = __APP_VERSION__;

/** The git commit this build is from (the full SHA), or "unknown" when the build had none. */
export const GIT_COMMIT: string = __GIT_COMMIT__;
