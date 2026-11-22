'use strict';

/**
 * CryptaLoom Electron shell (v1.0).
 *
 * The desktop window is a thin, same-origin front end for the local CLI:
 * it starts `cryptaloom serve`, waits for `/api/health`, then loads the
 * Web UI from 127.0.0.1. Source code is never uploaded and the renderer has
 * no Node access. Electron 22 is pinned deliberately: it is the last major
 * version that runs on Windows 7 SP1 and older Linux distributions.
 */

const { app, BrowserWindow, session, shell } = require('electron');
const { execFileSync, spawn } = require('node:child_process');
const fs = require('node:fs');
const http = require('node:http');
const os = require('node:os');
const path = require('node:path');

const PORT = Number.parseInt(process.env.CRYPTALOOM_PORT || '8765', 10);
const HOST = '127.0.0.1';
const BASE_URL = `http://${HOST}:${PORT}`;
const HEALTH_URL = `${BASE_URL}/api/health`;
const START_TIMEOUT_MS = 20_000;
const DEBUG = process.env.CRYPTALOOM_DESKTOP_DEBUG === '1';

let backend = null;
let backendOwned = false;
let mainWindow = null;
let quitting = false;

if (process.env.CRYPTALOOM_DESKTOP_GPU !== '1') {
  // Old Windows 7 GPU drivers are a common source of blank Electron windows.
  app.disableHardwareAcceleration();
}

function log(...values) {
  if (DEBUG) console.log('[desktop]', ...values);
}

function executableNames() {
  if (process.platform === 'win32') {
    return ['cryptaloom.exe', 'cryptaloom.cmd', 'cryptaloom.bat'];
  }
  return ['cryptaloom'];
}

function isExecutable(file) {
  try {
    const stat = fs.statSync(file);
    if (!stat.isFile()) return false;
    if (process.platform !== 'win32') fs.accessSync(file, fs.constants.X_OK);
    return true;
  } catch {
    return false;
  }
}

function candidateDirectories() {
  const directories = [];
  if (process.env.CRYPTALOOM_BIN) {
    const explicit = path.resolve(process.env.CRYPTALOOM_BIN);
    return isExecutable(explicit) ? [explicit] : [];
  }
  const home = os.homedir();
  if (process.platform === 'win32') {
    const local = process.env.LOCALAPPDATA || path.join(home, 'AppData', 'Local');
    directories.push(path.join(local, 'Programs', 'CryptaLoom', 'venv', 'Scripts'));
    directories.push(path.join(local, 'Programs', 'CryptaLoom', 'bin'));
  } else {
    directories.push(path.join(home, '.local', 'opt', 'cryptaloom', 'venv', 'bin'));
    directories.push(path.join(home, '.local', 'bin'));
    directories.push('/usr/local/bin');
    directories.push('/usr/bin');
  }
  for (const entry of (process.env.PATH || '').split(path.delimiter)) {
    if (entry) directories.push(entry);
  }
  const found = [];
  const seen = new Set();
  for (const directory of directories) {
    const resolved = path.resolve(directory);
    if (seen.has(resolved)) continue;
    seen.add(resolved);
    for (const name of executableNames()) {
      const candidate = path.join(resolved, name);
      if (isExecutable(candidate)) {
        found.push(candidate);
        break;
      }
    }
  }
  return found;
}

function findCli() {
  return candidateDirectories()[0] || null;
}

function spawnCli(binary) {
  const args = ['serve', '--port', String(PORT)];
  const options = {
    cwd: os.homedir(),
    env: { ...process.env, PYTHONUNBUFFERED: '1' },
    stdio: ['ignore', 'ignore', DEBUG ? 'inherit' : 'ignore'],
    windowsHide: true,
  };
  if (process.platform === 'win32' && /\.(cmd|bat)$/i.test(binary)) {
    const commandLine = `""${binary}" serve --port ${PORT}"`;
    return spawn(process.env.ComSpec || 'cmd.exe', ['/d', '/s', '/c', commandLine], options);
  }
  return spawn(binary, args, options);
}

function request(url, timeoutMs = 1_500) {
  return new Promise((resolve) => {
    const req = http.get(url, { timeout: timeoutMs }, (response) => {
      let body = '';
      response.setEncoding('utf8');
      response.on('data', (chunk) => {
        body += chunk;
        if (body.length > 256 * 1024) response.destroy();
      });
      response.on('end', () => resolve({ status: response.statusCode, body }));
    });
    req.on('timeout', () => req.destroy());
    req.on('error', () => resolve(null));
  });
}

async function healthCheck() {
  const response = await request(HEALTH_URL, 800);
  return response !== null && response.status === 200;
}

async function waitForBackend(timeoutMs) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    if (await healthCheck()) return true;
    if (backend && backend.exitCode !== null) return false;
    await new Promise((resolve) => setTimeout(resolve, 250));
  }
  return false;
}

async function ensureBackend() {
  if (await healthCheck()) {
    log('using an existing CryptaLoom service');
    return { ok: true, message: '' };
  }
  const binary = findCli();
  if (!binary) {
    return {
      ok: false,
      message:
        '没有找到本地 CryptaLoom CLI。请先安装 CLI 轮子或安装包，并确认 `cryptaloom --version` 可用；也可以用 CRYPTALOOM_BIN 指定可执行文件。',
    };
  }
  log('starting backend', binary);
  backend = spawnCli(binary);
  backendOwned = true;
  backend.once('error', (error) => log('backend spawn error', error.message));
  backend.once('exit', (code) => log('backend exited', code));
  if (await waitForBackend(START_TIMEOUT_MS)) return { ok: true, message: '' };
  return {
    ok: false,
    message: `本地服务在 ${Math.round(START_TIMEOUT_MS / 1000)} 秒内没有就绪。请检查 127.0.0.1:${PORT} 是否被占用，或运行 \`cryptaloom serve --port ${PORT}\` 查看错误。`,
  };
}

function escapeHtml(value) {
  return value
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#39;');
}

function statusPage(title, detail, loading = false) {
  const body = loading
    ? '<div class="spinner" aria-hidden="true"></div>'
    : `<p class="detail">${escapeHtml(detail)}</p>
       <p class="hint">安装说明与故障排查见 <code>docs/user-guide/install.md</code>。此窗口只连接 127.0.0.1，不会上传源码。</p>`;
  const html = `<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; img-src data:;">
<title>${escapeHtml(title)}</title>
<style>
  :root { color-scheme: light dark; font-family: "Segoe UI", system-ui, sans-serif; }
  body { margin: 0; min-height: 100vh; display: grid; place-items: center; background: #101820; color: #e8eef4; }
  main { width: min(680px, calc(100vw - 48px)); padding: 32px; border: 1px solid #34495e; border-radius: 12px; background: #172433; }
  h1 { font-size: 24px; margin: 0 0 16px; }
  .detail { line-height: 1.7; color: #c6d4e1; white-space: pre-wrap; }
  .hint { margin-top: 24px; font-size: 13px; color: #8fa6bb; line-height: 1.7; }
  code { background: #0d151d; padding: 2px 5px; border-radius: 4px; }
  .spinner { width: 34px; height: 34px; margin: 18px auto; border: 3px solid #34495e; border-top-color: #5dade2; border-radius: 50%; animation: spin 1s linear infinite; }
  @keyframes spin { to { transform: rotate(360deg); } }
</style></head>
<body><main><h1>${escapeHtml(title)}</h1>${body}</main></body></html>`;
  return `data:text/html;charset=utf-8,${encodeURIComponent(html)}`;
}

function installCsp() {
  session.defaultSession.webRequest.onHeadersReceived((details, callback) => {
    const headers = details.responseHeaders || {};
    headers['Content-Security-Policy'] = [
      "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; " +
        "img-src 'self' data:; font-src 'self' data:; connect-src 'self'; " +
        "object-src 'none'; base-uri 'self'; frame-ancestors 'none'",
    ];
    callback({ responseHeaders: headers });
  });
}

function createWindow(initialUrl) {
  mainWindow = new BrowserWindow({
    width: 1280,
    height: 820,
    minWidth: 960,
    minHeight: 640,
    show: false,
    backgroundColor: '#101820',
    title: 'CryptaLoom',
    webPreferences: {
      preload: path.join(__dirname, 'preload.js'),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: true,
      spellcheck: false,
    },
  });
  mainWindow.once('ready-to-show', () => mainWindow.show());
  mainWindow.on('closed', () => {
    mainWindow = null;
  });
  mainWindow.webContents.setWindowOpenHandler(({ url }) => {
    if (url.startsWith('https://')) void shell.openExternal(url);
    return { action: 'deny' };
  });
  mainWindow.webContents.on('will-navigate', (event, url) => {
    const target = new URL(url);
    if (target.origin !== BASE_URL && !url.startsWith('data:text/html')) event.preventDefault();
  });
  void mainWindow.loadURL(initialUrl);
}

async function showApp() {
  const page = await request(`${BASE_URL}/`, 2_000);
  if (page !== null && page.status === 200 && /<html/i.test(page.body)) {
    await mainWindow.loadURL(BASE_URL);
    return;
  }
  await mainWindow.loadURL(
    statusPage(
      'Web UI 资源缺失',
      `本地 API 已在 ${BASE_URL} 运行，但没有返回打包的 Web UI。请安装发布页提供的 1.0.0 wheel（其中包含 Web 资源），而不是仅包含 API 的旧包。`,
    ),
  );
}

async function boot() {
  const devUrl = process.env.CRYPTALOOM_DESKTOP_URL;
  if (devUrl) {
    createWindow(devUrl);
    return;
  }
  createWindow(statusPage('正在启动本地服务…', '', true));
  const result = await ensureBackend();
  if (!result.ok) {
    await mainWindow.loadURL(statusPage('无法启动 CryptaLoom 本地服务', result.message));
    return;
  }
  await showApp();
}

function stopBackend() {
  if (!backendOwned || !backend || backend.killed) return;
  backendOwned = false;
  const pid = backend.pid;
  backend = null;
  if (!pid) return;
  if (process.platform === 'win32') {
    try {
      execFileSync('taskkill', ['/pid', String(pid), '/T', '/F'], {
        stdio: 'ignore',
        windowsHide: true,
      });
    } catch {
      // The process may already have exited.
    }
    return;
  }
  try {
    process.kill(pid, 'SIGTERM');
  } catch {
    // The process may already have exited.
  }
}

if (!app.requestSingleInstanceLock()) {
  app.quit();
} else {
  app.on('second-instance', () => {
    if (!mainWindow) return;
    if (mainWindow.isMinimized()) mainWindow.restore();
    mainWindow.focus();
  });

  app.whenReady().then(() => {
    if (!process.env.CRYPTALOOM_DESKTOP_URL) installCsp();
    void boot();
    app.on('activate', () => {
      if (BrowserWindow.getAllWindows().length === 0) void boot();
    });
  });

  app.on('before-quit', () => {
    if (quitting) return;
    quitting = true;
    stopBackend();
  });

  app.on('window-all-closed', () => {
    stopBackend();
    if (process.platform !== 'darwin') app.quit();
  });
}
