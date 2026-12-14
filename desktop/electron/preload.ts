import { contextBridge, ipcRenderer } from "electron";
import type { BackendStatus } from "./backendManager";

const API_BASE_URL = "http://127.0.0.1:8000";

export interface DesktopBridgeApi {
  getApiBaseUrl: () => string;
  getBackendStatus: () => Promise<BackendStatus>;
  restartBackend: () => Promise<BackendStatus>;
  onBackendStatus: (listener: (status: BackendStatus) => void) => () => void;
}

const bridge: DesktopBridgeApi = {
  getApiBaseUrl: () => API_BASE_URL,
  getBackendStatus: () => ipcRenderer.invoke("backend:get-status") as Promise<BackendStatus>,
  restartBackend: () => ipcRenderer.invoke("backend:restart") as Promise<BackendStatus>,
  onBackendStatus: (listener) => {
    const handler = (_event: Electron.IpcRendererEvent, status: BackendStatus) => {
      listener(status);
    };
    ipcRenderer.on("backend:status", handler);
    return () => {
      ipcRenderer.removeListener("backend:status", handler);
    };
  },
};

contextBridge.exposeInMainWorld("desktopBridge", bridge);
