'use strict';

const { contextBridge, ipcRenderer } = require('electron');

const rawPort = process.env.CRYPTALOOM_PORT;
const parsedPort = rawPort ? Number(rawPort) : 8765;
const port =
  Number.isInteger(parsedPort) && parsedPort >= 1 && parsedPort <= 65535 ? parsedPort : 8765;

contextBridge.exposeInMainWorld(
  'cryptaloomDesktop',
  Object.freeze({
    apiBaseUrl: `http://127.0.0.1:${port}/api`,
    platform: process.platform,
    versions: Object.freeze({
      electron: process.versions.electron,
      chrome: process.versions.chrome,
      node: process.versions.node,
    }),
    chooseDirectory: () => ipcRenderer.invoke('cryptaloom:choose-directory'),
    runtimeInfo: () => ipcRenderer.invoke('cryptaloom:runtime-info'),
    showAbout: () => ipcRenderer.invoke('cryptaloom:show-about'),
    openHelp: () => ipcRenderer.invoke('cryptaloom:open-help'),
    checkUpdates: () => ipcRenderer.invoke('cryptaloom:check-updates'),
    quit: () => ipcRenderer.invoke('cryptaloom:quit'),
  }),
);
