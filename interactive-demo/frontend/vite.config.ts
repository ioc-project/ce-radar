// Copyright 2026 Cisco Systems, Inc. and its affiliates
//
// SPDX-License-Identifier: Apache-2.0

import { defineConfig, loadEnv } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, ".", "");
  const parsedPort = Number.parseInt(env.VITE_APP_CLIENT_PORT ?? "", 10);
  const clientPort = Number.isFinite(parsedPort) ? parsedPort : 8001;

  return {
    plugins: [react(), tailwindcss()],
    base: "/",
    server: {
      port: clientPort,
      strictPort: true,
    },
    preview: {
      port: clientPort,
      strictPort: true,
    },
    build: {
      sourcemap: false,
      cssCodeSplit: true,
      reportCompressedSize: false,
      target: "es2020",
    },
  };
});
