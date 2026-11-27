'use strict';

const { contextBridge, ipcRenderer } = require('electron');

const port = Number.parseInt(process.env.CRYPTALOOM_PORT || '8765', 10);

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
