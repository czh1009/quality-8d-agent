import path from "node:path";
import { app, BrowserWindow, ipcMain } from "electron";
import { BackendManager, type BackendStatus } from "./backendManager";

const appRoot = path.resolve(__dirname, "..");

let mainWindow: BrowserWindow | null = null;
let isQuitting = false;

const backendManager = new BackendManager({
  appRoot,
  host: "127.0.0.1",
  port: 8000,
  onStatusChange: (status: BackendStatus) => {
    if (mainWindow && !mainWindow.isDestroyed()) {
      mainWindow.webContents.send("backend:status", status);
    }
  },
});

function createMainWindow(): BrowserWindow {
  const win = new BrowserWindow({
    width: 1400,
    height: 880,
    minWidth: 1120,
    minHeight: 700,
    backgroundColor: "#F6F5F1",
    title: "Quality 8D Forensic Workbench",
    webPreferences: {
      preload: path.join(__dirname, "preload.cjs"),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: false,
    },
  });

  win.setMenuBarVisibility(false);

  win.webContents.on("did-finish-load", () => {
    win.webContents.send("backend:status", backendManager.getStatus());
  });

  const devServerUrl = process.env.VITE_DEV_SERVER_URL;
  if (devServerUrl) {
    void win.loadURL(devServerUrl);
  } else {
    void win.loadFile(path.join(appRoot, "dist", "index.html"));
  }

  win.on("closed", () => {
    if (mainWindow === win) {
      mainWindow = null;
    }
  });

  return win;
}

ipcMain.handle("backend:get-status", () => backendManager.getStatus());
ipcMain.handle("backend:restart", () => backendManager.restart());

app.commandLine.appendSwitch("proxy-bypass-list", "<-loopback>;127.0.0.1;localhost");

app.whenReady().then(() => {
  mainWindow = createMainWindow();
  void backendManager.start();

  app.on("activate", () => {
    if (BrowserWindow.getAllWindows().length === 0) {
      mainWindow = createMainWindow();
    }
  });
});

app.on("before-quit", (event) => {
  if (isQuitting) return;
  event.preventDefault();
  isQuitting = true;
  void backendManager.stop().finally(() => {
    app.quit();
  });
});

app.on("window-all-closed", () => {
  if (process.platform !== "darwin") {
    app.quit();
  }
});
