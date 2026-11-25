import { defineConfig, loadEnv } from "vite";
import react from "@vitejs/plugin-react";
import { execSync } from "node:child_process";
import path from "node:path";

function resolveGitSha(): string {
  const fromEnv = (
    process.env.VITE_GIT_SHA ||
    process.env.SENTRY_RELEASE ||
    ""
  ).trim();
  if (fromEnv) return fromEnv;
  try {
    return execSync("git rev-parse --short HEAD", { stdio: ["ignore", "pipe", "ignore"] })
      .toString()
      .trim();
  } catch {
    return "unknown";
  }
}

/**
 * Dev-only: inject X-API-Key from UC_API_KEY (repo .env / process env) on
 * proxied /v1 requests so owner endpoints (e.g. sim cancel) work without
 * bundling the key into the client. Production builds never see this.
 */
function ownerKeyProxyPlugin(apiKey: string) {
  return {
    name: "uc-owner-api-key-proxy",
    configureServer(server: { middlewares: { use: (fn: unknown) => void } }) {
      if (!apiKey) return;
      server.middlewares.use(
        (
          req: { url?: string; headers: Record<string, string | string[] | undefined> },
          _res: unknown,
          next: () => void,
        ) => {
          const url = req.url || "";
          if (url.startsWith("/v1/") && !req.headers["x-api-key"]) {
            req.headers["x-api-key"] = apiKey;
          }
          next();
        },
      );
    },
  };
}

export default defineConfig(({ mode }) => {
  // Prefer process.env; also read web/.env* and repo-root .env (parent of web/).
  const local = loadEnv(mode, process.cwd(), "");
  const root = loadEnv(mode, path.resolve(process.cwd(), ".."), "");
  const apiKey = (
    process.env.UC_API_KEY ||
    local.UC_API_KEY ||
    root.UC_API_KEY ||
    ""
  ).trim();

  const gitSha = resolveGitSha();

  return {
    plugins: [react(), ownerKeyProxyPlugin(apiKey)],
    define: {
      "import.meta.env.VITE_GIT_SHA": JSON.stringify(gitSha),
    },
    resolve: {
      alias: { "@": path.resolve(__dirname, "src") },
    },
    server: {
      port: 5173,
      proxy: {
        "/v1": {
          target: "http://127.0.0.1:8000",
          changeOrigin: true,
          configure: (proxy) => {
            // Ensure the key reaches uvicorn even if the browser omitted it.
            proxy.on("proxyReq", (proxyReq) => {
              if (apiKey && !proxyReq.getHeader("x-api-key")) {
                proxyReq.setHeader("X-API-Key", apiKey);
              }
            });
          },
        },
      },
    },
    test: {
      environment: "jsdom",
      include: ["src/**/*.test.ts", "src/**/*.test.tsx"],
    },
  };
});
