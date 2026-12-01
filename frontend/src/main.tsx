import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "./styles/index.css";
import { App } from "./App";
import { APP_VERSION, GIT_COMMIT } from "./config";
import { applyTheme } from "./utils/theme";

applyTheme("dark");

// The build's identity, readable from the browser's console: window.__RADAR_BUILD__.
(window as unknown as { __RADAR_BUILD__: unknown }).__RADAR_BUILD__ = Object.freeze({
  version: APP_VERSION,
  commit: GIT_COMMIT,
});

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
