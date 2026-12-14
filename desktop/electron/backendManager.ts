import { spawn, type ChildProcess } from "node:child_process";
import fs from "node:fs";
import http from "node:http";
import path from "node:path";

export type BackendLifecycleState =
  | "idle"
  | "starting"
  | "ready"
  | "reused"
  | "stopped"
  | "error";

export interface BackendStatus {
  state: BackendLifecycleState;
  apiBaseUrl: string;
  pid: number | null;
  ownsProcess: boolean;
  model: string | null;
  hasApiKey: boolean | null;
  dbPath: string | null;
  message: string;
  updatedAt: string;
}

interface HealthPayload {
  status?: string;
  db_path?: string;
  model?: string;
  has_api_key?: boolean;
}

export interface BackendManagerOptions {
  appRoot: string;
  host?: string;
  port?: number;
  startupTimeoutMs?: number;
  onStatusChange?: (status: BackendStatus) => void;
}

function nowIso(): string {
  return new Date().toISOString();
}

export class BackendManager {
  private readonly host: string;
  private readonly port: number;
  private readonly apiBaseUrl: string;
  private readonly backendDir: string;
  private readonly startupTimeoutMs: number;
  private readonly onStatusChange?: (status: BackendStatus) => void;

  private child: ChildProcess | null = null;
  private stopping = false;
  private recentLogs: string[] = [];
  private status: BackendStatus;

  constructor(options: BackendManagerOptions) {
    this.host = options.host ?? "127.0.0.1";
    this.port = options.port ?? 8000;
    this.apiBaseUrl = `http://${this.host}:${this.port}`;
    this.backendDir = path.resolve(options.appRoot, "..", "backend");
    this.startupTimeoutMs = options.startupTimeoutMs ?? 15000;
    this.onStatusChange = options.onStatusChange;
    this.status = {
      state: "idle",
      apiBaseUrl: this.apiBaseUrl,
      pid: null,
      ownsProcess: false,
      model: null,
      hasApiKey: null,
      dbPath: null,
      message: "等待初始化本地 FastAPI 后端",
      updatedAt: nowIso(),
    };
  }

  getApiBaseUrl(): string {
    return this.apiBaseUrl;
  }

  getStatus(): BackendStatus {
    return { ...this.status };
  }

  private updateStatus(partial: Partial<BackendStatus>): BackendStatus {
    this.status = {
      ...this.status,
      ...partial,
      apiBaseUrl: this.apiBaseUrl,
      updatedAt: nowIso(),
    };
    this.onStatusChange?.(this.getStatus());
    return this.getStatus();
  }

  private pushLog(chunk: Buffer | string): void {
    const lines = chunk
      .toString("utf8")
      .split(/\r?\n/)
      .map((line) => line.trim())
      .filter((line) => line.length > 0 && !line.includes("API_KEY"));
    if (lines.length === 0) return;
    this.recentLogs = [...this.recentLogs, ...lines].slice(-12);
  }

  async probeHealth(timeoutMs = 1500): Promise<HealthPayload | null> {
    return new Promise<HealthPayload | null>((resolve) => {
      let settled = false;
      const done = (val: HealthPayload | null) => {
        if (!settled) {
          settled = true;
          resolve(val);
        }
      };

      const req = http.request(
        {
          hostname: this.host,
          port: this.port,
          path: "/health",
          method: "GET",
          timeout: timeoutMs,
        },
        (res) => {
          if (res.statusCode !== 200) {
            res.resume();
            done(null);
            return;
          }
          const chunks: Buffer[] = [];
          res.on("data", (chunk: Buffer) => chunks.push(chunk));
          res.on("end", () => {
            try {
              const raw = Buffer.concat(chunks).toString("utf8");
              const data = JSON.parse(raw) as HealthPayload;
              done(data.status === "ok" ? data : null);
            } catch {
              done(null);
            }
          });
        },
      );

      req.on("timeout", () => {
        req.destroy();
        done(null);
      });
      req.on("error", () => {
        done(null);
      });
      req.end();
    });
  }

  async start(): Promise<BackendStatus> {
    this.stopping = false;

    const existing = await this.probeHealth(1500);
    if (existing) {
      return this.updateStatus({
        state: "reused",
        pid: this.child?.pid ?? null,
        ownsProcess: this.child !== null,
        model: existing.model ?? null,
        hasApiKey: existing.has_api_key ?? null,
        dbPath: existing.db_path ?? null,
        message: `已连接至运行中的 FastAPI 服务 (${this.apiBaseUrl})`,
      });
    }

    if (!fs.existsSync(this.backendDir)) {
      return this.updateStatus({
        state: "error",
        pid: null,
        ownsProcess: false,
        message: `未找到后端目录: ${this.backendDir}`,
      });
    }

    this.recentLogs = [];
    this.updateStatus({
      state: "starting",
      pid: null,
      ownsProcess: true,
      message: `正在拉起本地 FastAPI 侧车服务 (${this.apiBaseUrl})...`,
    });

    const proc = spawn(
      "uv",
      ["run", "q8d", "serve", "--host", this.host, "--port", String(this.port)],
      {
        cwd: this.backendDir,
        env: {
          ...process.env,
          PYTHONUTF8: "1",
        },
        windowsHide: true,
        stdio: ["ignore", "pipe", "pipe"],
      },
    );
    this.child = proc;

    proc.stdout?.on("data", (chunk: Buffer) => this.pushLog(chunk));
    proc.stderr?.on("data", (chunk: Buffer) => this.pushLog(chunk));
    proc.on("exit", (code) => {
      const wasOwning = this.child === proc;
      if (wasOwning) {
        this.child = null;
      }
      if (!this.stopping && wasOwning && this.status.state !== "error") {
        this.updateStatus({
          state: "stopped",
          pid: null,
          ownsProcess: false,
          message: `后端侧车进程已退出 (code=${code ?? "null"})`,
        });
      }
    });

    const deadline = Date.now() + this.startupTimeoutMs;
    while (Date.now() < deadline) {
      if (this.child !== proc) {
        const tail = this.recentLogs.slice(-3).join(" | ");
        return this.updateStatus({
          state: "error",
          pid: null,
          ownsProcess: false,
          message: tail ? `后端启动失败: ${tail}` : "后端侧车进程在就绪前意外退出",
        });
      }

      const health = await this.probeHealth(1000);
      if (health) {
        return this.updateStatus({
          state: "ready",
          pid: proc.pid ?? null,
          ownsProcess: true,
          model: health.model ?? null,
          hasApiKey: health.has_api_key ?? null,
          dbPath: health.db_path ?? null,
          message: `FastAPI 侧车已就绪 (PID ${proc.pid ?? "?"})`,
        });
      }

      await new Promise((resolve) => setTimeout(resolve, 300));
    }

    await this.stop();
    const tail = this.recentLogs.slice(-3).join(" | ");
    return this.updateStatus({
      state: "error",
      pid: null,
      ownsProcess: false,
      message: tail
        ? `等待后端 /health 超时 (${this.startupTimeoutMs}ms): ${tail}`
        : `等待后端 /health 超时 (${this.startupTimeoutMs}ms)`,
    });
  }

  async stop(): Promise<BackendStatus> {
    this.stopping = true;
    const proc = this.child;
    this.child = null;

    if (proc && proc.pid !== undefined) {
      const targetPid = proc.pid;
      await new Promise<void>((resolve) => {
        let settled = false;
        const finish = () => {
          if (!settled) {
            settled = true;
            resolve();
          }
        };

        proc.once("exit", finish);
        setTimeout(finish, 3000);

        if (process.platform === "win32") {
          const killer = spawn("taskkill", ["/PID", String(targetPid), "/T", "/F"], {
            stdio: "ignore",
            windowsHide: true,
          });
          killer.once("exit", () => {
            setTimeout(finish, 150);
          });
          killer.once("error", () => {
            try {
              proc.kill();
            } catch {
              // Ignore
            }
            finish();
          });
        } else {
          try {
            proc.kill("SIGTERM");
          } catch {
            finish();
          }
        }
      });
    }

    return this.updateStatus({
      state: "stopped",
      pid: null,
      ownsProcess: false,
      message: "本地 FastAPI 侧车已停止",
    });
  }

  async restart(): Promise<BackendStatus> {
    await this.stop();
    return this.start();
  }
}
