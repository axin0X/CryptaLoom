'use strict';

/**
 * CryptaLoom Electron shell.
 *
 * The desktop window is a thin, same-origin front end for the local CLI:
 * it starts `cryptaloom serve`, waits for `/api/health`, then loads the
 * Web UI from 127.0.0.1. Source code is never uploaded and the renderer has
 * no Node access. Electron is pinned to the supported 45.x major in
 * apps/desktop/package.json and must stay on a release line with upstream
 * security maintenance.
 */

const { app, BrowserWindow, Menu, dialog, ipcMain, session, shell } = require('electron');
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

app.setName('CryptaLoom');
if (process.platform === 'win32') app.setAppUserModelId('io.cryptaloom.desktop');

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
  if (response === null || response.status !== 200) return false;
  try {
    const health = JSON.parse(response.body);
    return (
      health !== null &&
      typeof health === 'object' &&
      health.status === 'ok' &&
      health.service === 'cryptaloom' &&
      typeof health.version === 'string' &&
      health.version.length > 0
    );
  } catch {
    return false;
  }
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
    ? `<div class="loader"><div class="spinner" aria-hidden="true"></div><p>正在连接 127.0.0.1 的本地服务…</p></div>`
    : `<p class="detail">${escapeHtml(detail)}</p>
       <p class="hint">安装说明与故障排查见 <code>docs/user-guide/install.md</code>。此窗口只连接 127.0.0.1，不会上传源码。</p>`;
  const html = `<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; img-src data:;">
<title>${escapeHtml(title)}</title>
<style>
  :root { color-scheme: dark; font-family: "Segoe UI", "Microsoft YaHei", system-ui, sans-serif; }
  * { box-sizing: border-box; }
  body {
    margin: 0; min-height: 100vh; display: grid; place-items: center;
    background: radial-gradient(720px 420px at 12% 0%, #15333a 0%, transparent 62%), #081217;
    color: #e8f0f4; padding: 24px;
  }
  main {
    width: min(720px, calc(100vw - 40px)); padding: 30px 32px 26px;
    border: 1px solid #2a414b; border-radius: 18px;
    background: linear-gradient(180deg, #12212a, #0e1a21);
    box-shadow: 0 24px 70px rgb(0 0 0 / 45%);
  }
  .brand { display: flex; align-items: center; gap: 12px; margin-bottom: 26px; }
  .mark {
    width: 42px; height: 42px; display: grid; place-items: center;
    border-radius: 12px; border: 1px solid rgb(255 255 255 / 20%);
    background: linear-gradient(140deg, #71ead7, #0e6b63);
    color: #04211e; font-size: 12px; font-weight: 800; letter-spacing: .04em;
  }
  .brand strong { display: block; font-size: 16px; letter-spacing: .01em; }
  .brand span { display: block; margin-top: 2px; font-size: 11px; color: #8ba4ae; letter-spacing: .04em; }
  .eyebrow { margin: 0 0 8px; color: #5be0cd; font-size: 10px; font-weight: 700; letter-spacing: .14em; }
  h1 { font-size: 25px; line-height: 1.3; margin: 0 0 14px; letter-spacing: -.02em; }
  .detail { margin: 0; line-height: 1.7; color: #c3d2da; font-size: 14px; white-space: pre-wrap; }
  .hint {
    margin: 22px 0 0; padding-top: 18px; border-top: 1px solid #263b45;
    color: #8ca3ad; font-size: 12px; line-height: 1.7;
  }
  code { background: #071014; border: 1px solid #233942; padding: 1px 5px; border-radius: 4px; color: #b8eee6; }
  .loader { display: flex; align-items: center; gap: 14px; padding: 6px 0 2px; color: #a8bcc4; }
  .loader p { margin: 0; font-size: 13px; }
  .spinner {
    width: 26px; height: 26px; flex: 0 0 auto; border: 2px solid #2b4651;
    border-top-color: #5be0cd; border-radius: 50%; animation: spin .9s linear infinite;
  }
  .foot { margin-top: 22px; color: #6f8791; font-size: 11px; letter-spacing: .02em; }
  @keyframes spin { to { transform: rotate(360deg); } }
  @media (prefers-reduced-motion: reduce) { .spinner { animation: none; } }
</style></head>
<body><main>
  <div class="brand"><span class="mark" aria-hidden="true">CL</span><div><strong>CryptaLoom</strong><span>后量子密码资产工作台</span></div></div>
  <p class="eyebrow">LOCAL DESKTOP</p>
  <h1>${escapeHtml(title)}</h1>
  ${body}
  <p class="foot">127.0.0.1 · 本地模式 · 不上传源码</p>
</main></body></html>`;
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

function isCryptaLoomPage(body) {
  return /<meta[^>]+name=["']cryptaloom-ui["'][^>]*>/i.test(body);
}

function isTrustedFrameUrl(value) {
  try {
    const parsed = new URL(value);
    return (
      parsed.protocol === 'http:' &&
      ['127.0.0.1', 'localhost', '[::1]', '::1'].includes(parsed.hostname)
    );
  } catch {
    return false;
  }
}

function installIpc() {
  ipcMain.handle('cryptaloom:choose-directory', async (event) => {
    if (!isTrustedFrameUrl(event.senderFrame?.url || '')) {
      throw new Error('untrusted desktop frame');
    }
    const window = BrowserWindow.fromWebContents(event.sender) || mainWindow;
    const result = await dialog.showOpenDialog(window, {
      title: '选择密码资产项目目录',
      buttonLabel: '使用此目录',
      properties: ['openDirectory', 'createDirectory'],
    });
    if (result.canceled || result.filePaths.length === 0) return null;
    return result.filePaths[0];
  });
  ipcMain.handle('cryptaloom:quit', (event) => {
    if (!isTrustedFrameUrl(event.senderFrame?.url || '')) {
      throw new Error('untrusted desktop frame');
    }
    app.quit();
    return true;
  });
}

function installMenu() {
  const isMac = process.platform === 'darwin';
  const template = [];
  if (isMac) template.push({ role: 'appMenu' });
  template.push({
    label: '文件',
    submenu: [{ role: 'close' }, ...(isMac ? [] : [{ type: 'separator' }, { role: 'quit' }])],
  });
  template.push({
    label: '视图',
    submenu: [
      { role: 'reload' },
      { role: 'toggleDevTools' },
      { type: 'separator' },
      { role: 'resetZoom' },
      { role: 'zoomIn' },
      { role: 'zoomOut' },
      { type: 'separator' },
      { role: 'togglefullscreen' },
    ],
  });
  template.push({
    label: '窗口',
    submenu: isMac
      ? [{ role: 'minimize' }, { role: 'zoom' }, { role: 'front' }]
      : [{ role: 'minimize' }, { role: 'close' }],
  });
  Menu.setApplicationMenu(Menu.buildFromTemplate(template));
}

function createWindow(initialUrl) {
  mainWindow = new BrowserWindow({
    width: 1320,
    height: 880,
    minWidth: 960,
    minHeight: 640,
    show: false,
    autoHideMenuBar: true,
    backgroundColor: '#0b141a',
    title: 'CryptaLoom — 后量子密码资产工作台',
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
  if (page !== null && page.status === 200 && isCryptaLoomPage(page.body)) {
    await mainWindow.loadURL(BASE_URL);
    return;
  }
  await mainWindow.loadURL(
    statusPage(
      'Web UI 资源缺失或端口被占用',
      `127.0.0.1:${PORT} 响应了请求，但它不是完整的 CryptaLoom 工作台。请确认端口未被其他服务占用，并安装与桌面壳版本匹配、包含 Web 资源的完整包（当前开发线为 v1.2.0）。`,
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
    installMenu();
    installIpc();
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
