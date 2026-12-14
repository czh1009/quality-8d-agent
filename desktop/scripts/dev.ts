import { spawn, type ChildProcess } from "node:child_process";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const rootDir = path.resolve(__dirname, "..");
const devServerUrl = "http://127.0.0.1:5173";

function killProcessTree(proc: ChildProcess | null): void {
  if (!proc || proc.pid === undefined) return;
  if (process.platform === "win32") {
    spawn("taskkill", ["/PID", String(proc.pid), "/T", "/F"], {
      stdio: "ignore",
      windowsHide: true,
    });
  } else {
    proc.kill("SIGTERM");
  }
}

async function waitForHttp(url: string, timeoutMs = 20000): Promise<void> {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    try {
      const resp = await fetch(url);
      if (resp.ok) return;
    } catch {
      // Retry until Vite is listening
    }
    await new Promise((resolve) => setTimeout(resolve, 250));
  }
  throw new Error(`Timed out waiting for Vite dev server at ${url}`);
}

async function run(): Promise<void> {
  const buildProc = spawn("bun", ["run", "build:electron"], {
    cwd: rootDir,
    stdio: "inherit",
    shell: process.platform === "win32",
  });
  const buildExit = await new Promise<number>((resolve) => {
    buildProc.on("close", (code) => resolve(code ?? 1));
  });
  if (buildExit !== 0) {
    process.exit(buildExit);
  }

  const viteProc = spawn("bun", ["run", "dev:renderer"], {
    cwd: rootDir,
    stdio: "inherit",
    shell: process.platform === "win32",
  });

  let electronProc: ChildProcess | null = null;
  const cleanup = () => {
    killProcessTree(electronProc);
    killProcessTree(viteProc);
  };
  process.on("SIGINT", cleanup);
  process.on("SIGTERM", cleanup);

  try {
    await waitForHttp(devServerUrl);
    electronProc = spawn("bun", ["x", "electron", "."], {
      cwd: rootDir,
      stdio: "inherit",
      shell: process.platform === "win32",
      env: {
        ...process.env,
        VITE_DEV_SERVER_URL: devServerUrl,
      },
    });
    const code = await new Promise<number>((resolve) => {
      electronProc?.on("close", (exitCode) => resolve(exitCode ?? 0));
    });
    cleanup();
    process.exit(code);
  } catch (err) {
    console.error(err);
    cleanup();
    process.exit(1);
  }
}

void run();
