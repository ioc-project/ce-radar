/// <reference types="vite/client" />

// Only the dev-server port is configurable: the detection responses are read
// from preload_artifacts/ until the cognition store client exists.
interface ImportMetaEnv {
  readonly VITE_APP_CLIENT_PORT?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
