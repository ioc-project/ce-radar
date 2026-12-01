/// <reference types="vite/client" />

// Where the UI reads from; defaults in src/config.ts, documented in README.md.
interface ImportMetaEnv {
  readonly VITE_APP_CLIENT_PORT?: string;
  readonly VITE_SCOPE_API_URL?: string;
  readonly VITE_MGMT_API_URL?: string;
  readonly VITE_STORE_NAMESPACE?: string;
  readonly VITE_CE_NAME?: string;
  readonly VITE_POLL_INTERVAL_SECONDS?: string;
}

// Set at build time by vite.config.ts.
declare const __APP_VERSION__: string;
declare const __GIT_COMMIT__: string;

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
