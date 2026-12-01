import { execSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { defineConfig, loadEnv } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

/** The version in package.json, which is also the release tag of the image. */
function packageVersion(): string {
  const pkg = JSON.parse(readFileSync("package.json", "utf8")) as { version?: string };
  return pkg.version ?? "unknown";
}

/** The commit the build is from: GIT_COMMIT (the image build passes it, its context has no .git),
    else the checkout's HEAD, else "unknown". */
function gitCommit(env: Record<string, string>): string {
  const given = (env.GIT_COMMIT ?? "").trim();
  if (given) return given;
  try {
    return execSync("git rev-parse HEAD", { stdio: ["ignore", "pipe", "ignore"] })
      .toString()
      .trim();
  } catch {
    return "unknown";
  }
}

// https://vite.dev/config/
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, ".", "");
  const parsedPort = Number.parseInt(env.VITE_APP_CLIENT_PORT ?? "", 10);
  const clientPort = Number.isFinite(parsedPort) ? parsedPort : 3000;

  return {
    plugins: [react(), tailwindcss()],
    define: {
      __APP_VERSION__: JSON.stringify(packageVersion()),
      __GIT_COMMIT__: JSON.stringify(gitCommit(env)),
    },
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
