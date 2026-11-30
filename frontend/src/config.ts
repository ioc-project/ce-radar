/** A URL without the trailing slash, so paths can be appended to it. */
function base(url: string | undefined, fallback: string): string {
  return (url?.trim() || fallback).replace(/\/+$/, "");
}

function seconds(value: string | undefined, fallback: number): number {
  const parsed = Number(value);
  return Number.isFinite(parsed) && parsed > 0 ? parsed : fallback;
}

/** The cognition store (SCOPE API) the detector's results are read from. */
export const SCOPE_API_URL = base(
  import.meta.env.VITE_SCOPE_API_URL,
  "http://localhost:8081",
);

/** The CF management API the application is read from. */
export const MGMT_API_URL = base(
  import.meta.env.VITE_MGMT_API_URL,
  "http://localhost:9000/api",
);

/** The CE's store namespaces are this prefix plus `.output` and `.history`. */
export const STORE_NAMESPACE =
  import.meta.env.VITE_STORE_NAMESPACE?.trim() || "ioc.ce.radar";

/** Our cognition engine's name in the management plane; the application is
    the multi-agent system it is attached to. */
export const CE_NAME =
  import.meta.env.VITE_CE_NAME?.trim() || "ioc-radar";

/** How often the application, the sessions and an open detection history are read again. */
export const POLL_INTERVAL_MS =
  seconds(import.meta.env.VITE_POLL_INTERVAL_SECONDS, 10) * 1000;
