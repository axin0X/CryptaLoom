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

const {
  app,
  BrowserWindow,
  Menu,
  Tray,
  dialog,
  ipcMain,
  nativeImage,
  screen,
  session,
  shell,
} = require('electron');
const { execFileSync, spawn } = require('node:child_process');
const fs = require('node:fs');
const http = require('node:http');
const https = require('node:https');
const os = require('node:os');
const path = require('node:path');

const FALLBACK_PORT = 8765;
const PORT_TEXT = process.env.CRYPTALOOM_PORT || String(FALLBACK_PORT);
const PORT = /^\d+$/.test(PORT_TEXT) ? Number.parseInt(PORT_TEXT, 10) : Number.NaN;
const PORT_ERROR =
  Number.isInteger(PORT) && PORT >= 1 && PORT <= 65_535
    ? null
    : `CRYPTALOOM_PORT=${JSON.stringify(PORT_TEXT)} 不是有效端口；应为 1–65535 的整数。`;
const HOST = '127.0.0.1';
const BASE_URL = `http://${HOST}:${
  Number.isInteger(PORT) && PORT >= 1 && PORT <= 65_535 ? PORT : FALLBACK_PORT
}`;
const TRUSTED_FRAME_ORIGIN = (() => {
  try {
    return new URL(process.env.CRYPTALOOM_DESKTOP_URL || BASE_URL).origin;
  } catch {
    return BASE_URL;
  }
})();
const HEALTH_URL = `${BASE_URL}/api/health`;
const START_TIMEOUT_MS = 20_000;
const DEBUG = process.env.CRYPTALOOM_DESKTOP_DEBUG === '1';
const RELEASES_URL = 'https://github.com/axin0X/CryptaLoom/releases';
const LATEST_RELEASE_API =
  process.env.CRYPTALOOM_UPDATE_API ||
  'https://api.github.com/repos/axin0X/CryptaLoom/releases/latest';

let backend = null;
let backendOwned = false;
let backendLog = '';
let backendExit = null;
let backendSpawnError = null;
let backendWatchTimer = null;
let backendHealthMisses = 0;
let mainWindow = null;
let helpWindow = null;
let tray = null;
let quitting = false;
let bootInProgress = false;
let trayHintShown = false;
let rendererRecoveryAt = 0;
let unresponsivePromptOpen = false;

app.setName('CryptaLoom');
if (process.platform === 'win32') app.setAppUserModelId('io.cryptaloom.desktop');
if (process.env.CRYPTALOOM_DESKTOP_USER_DATA) {
  // Keep E2E and portable runs away from the real window/update state.
  app.setPath('userData', path.resolve(process.env.CRYPTALOOM_DESKTOP_USER_DATA));
}

// electron-builder injects the package version into app.getVersion(); using it
// here keeps the status/help pages correct without a second hard-coded copy.
const APP_VERSION = app.getVersion();

function logPath() {
  return path.join(app.getPath('userData'), 'logs', 'desktop.log');
}

function formatLogValue(value) {
  if (value instanceof Error) return `${value.name}: ${value.message}`;
  if (typeof value === 'string') return value;
  try {
    return JSON.stringify(value);
  } catch {
    return String(value);
  }
}

function log(...values) {
  if (DEBUG) console.log('[desktop]', ...values);
  try {
    const file = logPath();
    fs.mkdirSync(path.dirname(file), { recursive: true });
    if (fs.existsSync(file) && fs.statSync(file).size > 2_000_000) {
      fs.writeFileSync(file, '', 'utf8');
    }
    const line = `[${new Date().toISOString()}] ${values.map(formatLogValue).join(' ')}\n`;
    fs.appendFileSync(file, line, 'utf8');
  } catch {
    // Logging must never break the desktop shell.
  }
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

function bundledBackendDirectory() {
  if (!process.resourcesPath) return null;
  const directory = path.join(process.resourcesPath, 'backend');
  return executableNames().some((name) => isExecutable(path.join(directory, name)))
    ? directory
    : null;
}

function candidateDirectories() {
  const directories = [];
  if (process.env.CRYPTALOOM_BIN) {
    const explicit = path.resolve(process.env.CRYPTALOOM_BIN);
    return isExecutable(explicit) ? [explicit] : [];
  }
  const bundled = bundledBackendDirectory();
  if (bundled) directories.push(bundled);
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
    // Keep stderr even when the window is not in debug mode: a failed bind is
    // the only actionable clue on the status page. stdout stays ignored.
    stdio: ['ignore', 'ignore', 'pipe'],
    windowsHide: true,
  };
  let child;
  try {
    if (process.platform === 'win32' && /\.(cmd|bat)$/i.test(binary)) {
      const commandLine = `""${binary}" serve --port ${PORT}"`;
      child = spawn(process.env.ComSpec || 'cmd.exe', ['/d', '/s', '/c', commandLine], options);
    } else {
      child = spawn(binary, args, options);
    }
  } catch (error) {
    throw new Error(`无法启动本地 CryptaLoom CLI（${binary}）：${error.message}`);
  }
  backendLog = '';
  if (child.stderr) {
    child.stderr.setEncoding('utf8');
    child.stderr.on('data', (chunk) => {
      backendLog += chunk;
      if (backendLog.length > 12_000) backendLog = backendLog.slice(-12_000);
      if (DEBUG) console.error('[backend]', chunk.trimEnd());
    });
  }
  child.once('error', (error) => {
    backendSpawnError = error;
    backendExit = { code: null, signal: null };
    log('backend spawn error', error.message);
  });
  return child;
}

function backendDiagnostics() {
  const text = backendLog.trim();
  if (backendSpawnError) {
    return `无法执行本地 CLI：${backendSpawnError.message}`;
  }
  if (!text) return '本地服务没有输出 stderr；可能是端口被占用、CLI 缺少依赖或进程立即退出。';
  const lines = text.split(/\r?\n/).filter(Boolean);
  return lines.slice(-12).join('\n');
}

function request(url, timeoutMs = 1_500, maxBytes = 256 * 1024) {
  return new Promise((resolve) => {
    let settled = false;
    const finish = (value) => {
      if (settled) return;
      settled = true;
      resolve(value);
    };
    const req = http.get(url, { timeout: timeoutMs }, (response) => {
      let body = '';
      response.setEncoding('utf8');
      response.on('data', (chunk) => {
        body += chunk;
        if (body.length > maxBytes) {
          response.destroy();
          finish(null);
        }
      });
      response.on('end', () => finish({ status: response.statusCode, body }));
      response.on('aborted', () => finish(null));
      response.on('error', () => finish(null));
    });
    req.on('timeout', () => {
      req.destroy();
      finish(null);
    });
    req.on('error', () => finish(null));
  });
}

async function healthInfo() {
  const response = await request(HEALTH_URL, 800);
  if (response === null || response.status !== 200) return null;
  try {
    const health = JSON.parse(response.body);
    if (
      health === null ||
      typeof health !== 'object' ||
      health.status !== 'ok' ||
      health.service !== 'cryptaloom' ||
      typeof health.version !== 'string' ||
      health.version.length === 0
    ) {
      return null;
    }
    return health;
  } catch {
    return null;
  }
}

function healthVersionMessage(health) {
  return (
    `桌面壳版本为 ${APP_VERSION}，但 127.0.0.1:${PORT} 上的本地服务报告 ${health.version}。` +
    '两者不是同一个构建，页面与 API 可能不兼容。请关闭旧服务，安装与桌面壳同版本的 CLI 后重试；' +
    '如果使用 CRYPTALOOM_PORT，请确认端口指向正确的构建。'
  );
}

async function waitForBackend(timeoutMs) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    const health = await healthInfo();
    if (health !== null) return health;
    if (backendSpawnError) return null;
    if (backend && backend.exitCode !== null) return null;
    await new Promise((resolve) => setTimeout(resolve, 250));
  }
  return null;
}

async function ensureBackend() {
  // A retry can run while the previous child is still winding down. Stop the
  // tracked child first so two servers cannot race for the same port; an
  // externally managed service is never touched by stopBackend.
  if (backendOwned) stopBackend();
  const existing = await healthInfo();
  if (existing !== null) {
    if (existing.version !== APP_VERSION) {
      log('existing service version mismatch', existing.version);
      return {
        ok: false,
        message: healthVersionMessage(existing),
      };
    }
    log('using an existing CryptaLoom service');
    return { ok: true, message: '' };
  }
  const binary = findCli();
  if (!binary) {
    return {
      ok: false,
      message:
        '没有找到本地 CryptaLoom 后端。请安装桌面端（安装包自带 resources/backend），或在源码运行时先安装 CLI 轮子；也可以用 CRYPTALOOM_BIN 指定可执行文件。',
    };
  }
  log('starting backend', binary);
  backendExit = null;
  backendSpawnError = null;
  backendLog = '';
  backend = spawnCli(binary);
  backendOwned = true;
  backend.once('exit', (code, signal) => {
    backendExit = { code, signal };
    log('backend exited', code, signal);
    handleBackendExit(code, signal);
  });
  const health = await waitForBackend(START_TIMEOUT_MS);
  if (health === null) {
    const exit = backendExit ? `（退出码 ${backendExit.code ?? '—'}）` : '';
    const diagnostics = backendDiagnostics();
    const reason = backendSpawnError
      ? `本地 CLI 无法启动：${backendSpawnError.message}`
      : `本地服务在 ${Math.round(START_TIMEOUT_MS / 1000)} 秒内没有就绪${exit}`;
    stopBackend();
    return {
      ok: false,
      message:
        `${reason}。` +
        `127.0.0.1:${PORT} 可能被占用，或 CLI 启动失败。后端 stderr：\n${diagnostics}`,
    };
  }
  if (health.version !== APP_VERSION) {
    stopBackend();
    return {
      ok: false,
      message: healthVersionMessage(health),
    };
  }
  return { ok: true, message: '' };
}

function escapeHtml(value) {
  return value
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#39;');
}

function statusPage(title, detail, loading = false, retry = false) {
  const body = loading
    ? `<div class="loader"><div class="spinner" aria-hidden="true"></div><p>正在连接 127.0.0.1 的本地服务…</p></div>`
    : `<p class="detail">${escapeHtml(detail)}</p>
       ${
         retry
           ? `<div class="actions"><a class="button" href="cryptaloom-retry:">重新尝试</a>
              <a class="button button--ghost" href="cryptaloom-help:">打开帮助</a></div>`
           : ''
       }
       <p class="hint">使用帮助见菜单「帮助 → 使用帮助」。此窗口只连接 127.0.0.1，不会上传源码。</p>`;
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
  .actions { display: flex; flex-wrap: wrap; gap: 10px; margin-top: 22px; }
  .button {
    display: inline-flex; align-items: center; min-height: 34px; padding: 0 14px;
    border-radius: 8px; border: 1px solid #5be0cd; color: #04211e;
    background: #5be0cd; font-size: 13px; font-weight: 650; text-decoration: none;
  }
  .button--ghost { background: transparent; color: #b8eee6; border-color: #2a414b; }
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
  <p class="eyebrow">LOCAL DESKTOP · v${escapeHtml(APP_VERSION)}</p>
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

function cryptaLoomUiVersion(body) {
  const match = /<meta[^>]+name=["']cryptaloom-ui-version["'][^>]*content=["']([^"']+)["']/i.exec(
    body,
  );
  return match?.[1] ?? null;
}

function isTrustedFrameUrl(value) {
  try {
    return new URL(value).origin === TRUSTED_FRAME_ORIGIN;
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
  ipcMain.handle('cryptaloom:quit', async (event) => {
    if (!isTrustedFrameUrl(event.senderFrame?.url || '')) {
      throw new Error('untrusted desktop frame');
    }
    return await requestQuit();
  });
  ipcMain.handle('cryptaloom:runtime-info', (event) => {
    if (!isTrustedFrameUrl(event.senderFrame?.url || '')) {
      throw new Error('untrusted desktop frame');
    }
    return {
      appVersion: APP_VERSION,
      backendOwned,
      port: PORT,
    };
  });
  ipcMain.handle('cryptaloom:show-about', async (event) => {
    if (!isTrustedFrameUrl(event.senderFrame?.url || '')) {
      throw new Error('untrusted desktop frame');
    }
    await showAbout();
    return true;
  });
  ipcMain.handle('cryptaloom:open-help', async (event) => {
    if (!isTrustedFrameUrl(event.senderFrame?.url || '')) {
      throw new Error('untrusted desktop frame');
    }
    await openHelp();
    return true;
  });
  ipcMain.handle('cryptaloom:check-updates', async (event) => {
    if (!isTrustedFrameUrl(event.senderFrame?.url || '')) {
      throw new Error('untrusted desktop frame');
    }
    await checkForUpdates(true);
    return true;
  });
}

function windowStatePath() {
  return path.join(app.getPath('userData'), 'window-state.json');
}

function readWindowState() {
  try {
    const raw = JSON.parse(fs.readFileSync(windowStatePath(), 'utf8'));
    if (!raw || typeof raw !== 'object' || !raw.bounds) return null;
    const bounds = raw.bounds;
    if (
      !Number.isFinite(bounds.x) ||
      !Number.isFinite(bounds.y) ||
      !Number.isFinite(bounds.width) ||
      !Number.isFinite(bounds.height) ||
      bounds.width < 960 ||
      bounds.height < 640
    ) {
      return null;
    }
    const visible = screen.getAllDisplays().some((display) => {
      const area = display.workArea;
      return (
        bounds.x < area.x + area.width &&
        bounds.x + bounds.width > area.x &&
        bounds.y < area.y + area.height &&
        bounds.y + bounds.height > area.y
      );
    });
    if (!visible) return null;
    return { bounds, maximized: raw.maximized === true };
  } catch {
    return null;
  }
}

function saveWindowState() {
  if (!mainWindow || mainWindow.isDestroyed()) return;
  try {
    const maximized = mainWindow.isMaximized();
    const bounds =
      maximized || mainWindow.isFullScreen()
        ? mainWindow.getNormalBounds()
        : mainWindow.getBounds();
    fs.mkdirSync(path.dirname(windowStatePath()), { recursive: true });
    fs.writeFileSync(windowStatePath(), JSON.stringify({ bounds, maximized }, null, 2), 'utf8');
  } catch (error) {
    log('cannot save window state', error.message);
  }
}

function showMainWindow() {
  if (!mainWindow) {
    void boot();
    return;
  }
  if (mainWindow.isMinimized()) mainWindow.restore();
  mainWindow.show();
  mainWindow.focus();
}

async function openHelp() {
  if (helpWindow && !helpWindow.isDestroyed()) {
    if (helpWindow.isMinimized()) helpWindow.restore();
    helpWindow.show();
    helpWindow.focus();
    return;
  }
  helpWindow = new BrowserWindow({
    width: 920,
    height: 760,
    minWidth: 720,
    minHeight: 520,
    title: 'CryptaLoom 使用帮助',
    autoHideMenuBar: true,
    backgroundColor: '#0b141a',
    webPreferences: {
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: true,
      spellcheck: false,
    },
  });
  helpWindow.webContents.setWindowOpenHandler(({ url }) => {
    if (url.startsWith('https://')) void shell.openExternal(url);
    return { action: 'deny' };
  });
  helpWindow.webContents.on('will-navigate', (event, url) => {
    if (!url.startsWith('file://')) {
      event.preventDefault();
      if (url.startsWith('https://')) void shell.openExternal(url);
    }
  });
  helpWindow.webContents.on('will-redirect', (event, url) => {
    if (url.startsWith('file://')) return;
    event.preventDefault();
    if (url.startsWith('https://')) void shell.openExternal(url);
  });
  helpWindow.on('closed', () => {
    helpWindow = null;
  });
  await helpWindow.loadFile(path.join(__dirname, 'help.html'));
}

async function showMessage(options) {
  if (mainWindow && !mainWindow.isDestroyed() && mainWindow.isVisible()) {
    return await dialog.showMessageBox(mainWindow, options);
  }
  return await dialog.showMessageBox(options);
}

async function activeScanCount() {
  if (PORT_ERROR) return 0;
  const response = await request(`${BASE_URL}/api/scans?limit=500`, 1_500, 4 * 1024 * 1024);
  if (response === null || response.status !== 200) return null;
  try {
    const scans = JSON.parse(response.body);
    if (!Array.isArray(scans)) return null;
    return scans.filter((scan) => scan?.status === 'queued' || scan?.status === 'running').length;
  } catch {
    return null;
  }
}

async function requestQuit() {
  if (quitting) return false;
  const active = await activeScanCount();
  if (active !== null && active > 0) {
    try {
      const response = await showMessage({
        type: 'warning',
        title: '仍有扫描在执行',
        message: `当前有 ${active} 个排队或运行中的扫描`,
        detail:
          '退出桌面端会停止由桌面壳启动的本地服务，正在执行的扫描会被中断。\n' +
          '如果本地服务由外部 cryptaloom serve 提供，服务会继续运行。',
        buttons: ['仍然退出', '取消'],
        defaultId: 1,
        cancelId: 1,
        noLink: true,
      });
      if (response.response !== 0) return false;
    } catch (error) {
      log('cannot show quit confirmation', error.message);
      return false;
    }
  }
  app.quit();
  return true;
}

async function showAbout() {
  const health = await healthInfo();
  const backendLine = health
    ? `本地服务 ${health.version} · Python ${health.py_version} · schema v${health.schema_version}`
    : '本地服务未连接';
  const response = await showMessage({
    type: 'info',
    title: '关于 CryptaLoom',
    message: `CryptaLoom Desktop ${APP_VERSION}`,
    detail: [
      '后量子密码资产发现、评估与迁移工作台。源码与扫描结果只在本机流转。',
      `Electron ${process.versions.electron} · Chromium ${process.versions.chrome} · Node ${process.versions.node}`,
      backendLine,
      `本地地址 127.0.0.1:${PORT}`,
      '安装包当前未签名；更新采用手动检查，不会静默下载或安装。',
    ].join('\n'),
    buttons: ['打开使用帮助', '关闭'],
    defaultId: 1,
    cancelId: 1,
    noLink: true,
  });
  if (response.response === 0) await openHelp();
}

function versionTuple(value) {
  return String(value)
    .replace(/^v/i, '')
    .split(/[.-]/)
    .map((part) => Number.parseInt(part, 10))
    .map((part) => (Number.isFinite(part) ? part : 0));
}

function compareVersions(left, right) {
  const a = versionTuple(left);
  const b = versionTuple(right);
  const length = Math.max(a.length, b.length);
  for (let index = 0; index < length; index += 1) {
    const difference = (a[index] || 0) - (b[index] || 0);
    if (difference !== 0) return difference;
  }
  return 0;
}

function fetchJson(url, timeoutMs = 6_000) {
  return new Promise((resolve) => {
    const request = https.get(
      url,
      {
        timeout: timeoutMs,
        headers: {
          Accept: 'application/vnd.github+json',
          'User-Agent': `CryptaLoom-Desktop/${APP_VERSION}`,
        },
      },
      (response) => {
        let body = '';
        response.setEncoding('utf8');
        response.on('data', (chunk) => {
          body += chunk;
          if (body.length > 512 * 1024) response.destroy();
        });
        response.on('end', () => {
          if (response.statusCode !== 200) {
            resolve(null);
            return;
          }
          try {
            resolve(JSON.parse(body));
          } catch {
            resolve(null);
          }
        });
      },
    );
    request.on('timeout', () => request.destroy());
    request.on('error', () => resolve(null));
  });
}

async function checkForUpdates(interactive) {
  if (quitting) return;
  const release = await fetchJson(LATEST_RELEASE_API);
  if (!interactive) {
    // Startup checks stay silent unless there is a newer release to announce.
    if (!release || typeof release.tag_name !== 'string') return;
    if (compareVersions(release.tag_name, APP_VERSION) <= 0) return;
  }
  if (!release || typeof release.tag_name !== 'string') {
    const response = await showMessage({
      type: 'warning',
      title: '检查更新',
      message: '无法读取更新信息',
      detail:
        '仓库可能是私有的、网络不可达，或 Releases API 暂时不可用。' +
        '不会自动下载或安装任何文件；可以手动打开发布页查看。',
      buttons: ['打开发布页', '关闭'],
      defaultId: 1,
      cancelId: 1,
      noLink: true,
    });
    if (response.response === 0) void shell.openExternal(RELEASES_URL);
    return;
  }
  const newer = compareVersions(release.tag_name, APP_VERSION) > 0;
  const response = await showMessage({
    type: newer ? 'info' : 'none',
    title: '检查更新',
    message: newer ? `发现新版本 ${release.tag_name}` : '当前已是最新版本',
    detail: newer
      ? `当前 ${APP_VERSION} · 最新 ${release.tag_name}。\n` +
        '安装包尚未签名，本壳不会自动下载或安装；请从发布页手动获取并校验。'
      : `当前 ${APP_VERSION}。发布页：${RELEASES_URL}`,
    buttons: newer ? ['打开发布页', '关闭'] : ['打开发布页', '关闭'],
    defaultId: 1,
    cancelId: 1,
    noLink: true,
  });
  if (response.response === 0) void shell.openExternal(RELEASES_URL);
}

function createTray() {
  if (tray) return;
  try {
    const iconPath = path.join(__dirname, 'assets', 'icon.png');
    let image = nativeImage.createFromPath(iconPath);
    if (image.isEmpty()) image = nativeImage.createEmpty();
    tray = new Tray(image.resize({ width: 16, height: 16 }));
    tray.setToolTip('CryptaLoom · 本地密码资产工作台');
    tray.setContextMenu(
      Menu.buildFromTemplate([
        { label: '显示 CryptaLoom', click: showMainWindow },
        { label: '检查更新…', click: () => void checkForUpdates(true) },
        { type: 'separator' },
        {
          label: '退出 CryptaLoom',
          click: () => {
            void requestQuit();
          },
        },
      ]),
    );
    tray.on('click', showMainWindow);
    tray.on('double-click', showMainWindow);
  } catch (error) {
    log('tray unavailable', error.message);
    tray = null;
  }
}

function handleBackendExit(code, signal) {
  if (quitting || bootInProgress || !backendOwned) return;
  stopBackendWatch();
  backendOwned = false;
  backend = null;
  const detail =
    `本地服务已退出（code ${code ?? '—'}${signal ? `, signal ${signal}` : ''}）。` +
    `\n\n后端 stderr：\n${backendDiagnostics()}`;
  if (mainWindow && !mainWindow.isDestroyed()) {
    void mainWindow.loadURL(statusPage('本地服务已退出', detail, false, true));
  }
}

function installMenu() {
  const isMac = process.platform === 'darwin';
  const template = [];
  if (isMac) {
    template.push({
      label: app.name,
      submenu: [
        { role: 'about' },
        { type: 'separator' },
        { role: 'hide' },
        { role: 'hideOthers' },
        { role: 'unhide' },
        { type: 'separator' },
        {
          label: '退出 CryptaLoom',
          accelerator: 'Command+Q',
          click: () => void requestQuit(),
        },
      ],
    });
  }
  template.push({
    label: '文件',
    submenu: [
      { role: 'close' },
      ...(isMac
        ? []
        : [
            { type: 'separator' },
            {
              label: '退出',
              accelerator: 'CommandOrControl+Q',
              click: () => void requestQuit(),
            },
          ]),
    ],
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
    label: '帮助',
    submenu: [
      { label: '使用帮助', click: () => void openHelp() },
      { label: '检查更新…', click: () => void checkForUpdates(true) },
      { type: 'separator' },
      { label: '关于 CryptaLoom', click: () => void showAbout() },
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

function fitBoundsToDisplay(bounds) {
  const display = screen.getDisplayMatching(bounds);
  const area = display.workArea;
  const width = Math.min(Math.max(960, bounds.width), area.width);
  const height = Math.min(Math.max(640, bounds.height), area.height);
  return {
    x: Math.min(Math.max(bounds.x, area.x), area.x + area.width - width),
    y: Math.min(Math.max(bounds.y, area.y), area.y + area.height - height),
    width,
    height,
  };
}

function defaultWindowBounds() {
  const area = screen.getPrimaryDisplay().workArea;
  const width = Math.min(1_320, area.width);
  const height = Math.min(880, area.height);
  return {
    x: Math.round(area.x + (area.width - width) / 2),
    y: Math.round(area.y + (area.height - height) / 2),
    width,
    height,
  };
}

function createWindow(initialUrl) {
  const state = readWindowState();
  const bounds = fitBoundsToDisplay(state ? state.bounds : defaultWindowBounds());
  mainWindow = new BrowserWindow({
    ...bounds,
    minWidth: Math.min(960, bounds.width),
    minHeight: Math.min(640, bounds.height),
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
  mainWindow.once('ready-to-show', () => {
    if (state?.maximized) mainWindow.maximize();
    mainWindow.show();
  });
  mainWindow.on('close', (event) => {
    saveWindowState();
    if (quitting || !tray) return;
    // Close hides to the tray; the tray menu is the explicit exit path. This
    // keeps the local backend and in-flight scans alive across a window close.
    event.preventDefault();
    mainWindow.hide();
    if (process.platform === 'win32' && !trayHintShown) {
      trayHintShown = true;
      try {
        tray.displayBalloon({
          title: 'CryptaLoom 仍在运行',
          content: '窗口已隐藏到托盘。使用托盘菜单可以重新打开或退出。',
        });
      } catch {
        // Balloons are best effort; the tray menu still works.
      }
    }
  });
  mainWindow.on('closed', () => {
    mainWindow = null;
  });
  mainWindow.webContents.setWindowOpenHandler(({ url }) => {
    if (isTrustedFrameUrl(url)) {
      try {
        const target = new URL(url);
        if (target.pathname.startsWith('/api/')) {
          mainWindow.webContents.downloadURL(url);
        } else {
          void mainWindow
            .loadURL(url)
            .catch((error) => log('cannot open local URL', error.message));
        }
      } catch (error) {
        log('invalid local window-open URL', error.message);
      }
      return { action: 'deny' };
    }
    if (url.startsWith('https://')) void shell.openExternal(url);
    return { action: 'deny' };
  });
  mainWindow.webContents.on('will-redirect', (event, url) => {
    if (url.startsWith('data:text/html') || isTrustedFrameUrl(url)) return;
    event.preventDefault();
    if (url.startsWith('https://')) void shell.openExternal(url);
  });
  mainWindow.webContents.on('will-navigate', (event, url) => {
    if (url.startsWith('cryptaloom-retry:')) {
      event.preventDefault();
      void boot();
      return;
    }
    if (url.startsWith('cryptaloom-help:')) {
      event.preventDefault();
      void openHelp();
      return;
    }
    try {
      const target = new URL(url);
      if (target.origin !== TRUSTED_FRAME_ORIGIN && !url.startsWith('data:text/html'))
        event.preventDefault();
    } catch {
      event.preventDefault();
    }
  });
  mainWindow.webContents.on('render-process-gone', (_event, details) => {
    log('renderer process gone', details.reason, details.exitCode);
    if (!quitting) {
      void recoverRenderer(`渲染进程已退出：${details.reason}（exit code ${details.exitCode}）。`);
    }
  });
  mainWindow.webContents.on('did-fail-load', (_event, code, description, url, isMainFrame) => {
    if (quitting || !isMainFrame || !url || url.startsWith('data:text/html')) return;
    log('page load failed', code, description, url);
    void loadStatusPage(
      '页面加载失败',
      `${description || '未知错误'}（${code}）\n\n目标：${url}\n\n本地服务可能已经停止，或端口被其他进程占用。`,
      true,
    );
  });
  mainWindow.webContents.on('unresponsive', () => {
    log('renderer unresponsive');
    void handleUnresponsive();
  });
  void mainWindow.loadURL(initialUrl).catch((error) => {
    log('initial load failed', error.message);
  });
}

async function loadStatusPage(title, detail, retry = true) {
  if (!mainWindow || mainWindow.isDestroyed()) return;
  try {
    await mainWindow.loadURL(statusPage(title, detail, false, retry));
  } catch (error) {
    log('cannot load status page', error.message);
  }
}

async function recoverRenderer(detail) {
  if (!mainWindow || mainWindow.isDestroyed() || quitting) return;
  const now = Date.now();
  if (now - rendererRecoveryAt < 10_000) {
    await loadStatusPage('页面仍未恢复', detail, true);
    return;
  }
  rendererRecoveryAt = now;
  log('recovering crashed renderer');
  try {
    mainWindow.webContents.reload();
  } catch (error) {
    log('renderer reload failed', error.message);
    await loadStatusPage('页面已崩溃', `${detail}\n\n自动重载未成功，请关闭窗口后重新打开。`, true);
    return;
  }
  setTimeout(() => {
    if (!mainWindow || mainWindow.isDestroyed() || quitting) return;
    if (mainWindow.webContents.isCrashed()) {
      void loadStatusPage(
        '页面已崩溃',
        `${detail}\n\n自动重载没有恢复页面，请关闭窗口后重新打开，或点击重新尝试。`,
        true,
      );
    }
  }, 4_000).unref?.();
}

async function handleUnresponsive() {
  if (
    quitting ||
    bootInProgress ||
    unresponsivePromptOpen ||
    !mainWindow ||
    mainWindow.isDestroyed()
  )
    return;
  unresponsivePromptOpen = true;
  try {
    const response = await showMessage({
      type: 'warning',
      title: 'CryptaLoom 页面未响应',
      message: '本地页面长时间没有响应',
      detail: '可以重新加载页面；正在运行的扫描仍留在本地服务中。',
      buttons: ['重新加载', '继续等待'],
      defaultId: 1,
      cancelId: 1,
      noLink: true,
    });
    if (response.response === 0) await recoverRenderer('页面被判定为无响应。');
  } finally {
    unresponsivePromptOpen = false;
  }
}

async function showApp() {
  const page = await request(`${BASE_URL}/`, 2_000);
  if (page !== null && page.status === 200 && isCryptaLoomPage(page.body)) {
    const uiVersion = cryptaLoomUiVersion(page.body);
    if (uiVersion !== APP_VERSION) {
      await mainWindow.loadURL(
        statusPage(
          'Web UI 版本不一致',
          `桌面壳版本 ${APP_VERSION}，Web UI 标记为 ${uiVersion ?? '未声明'}。` +
            `这通常是源码树里残留了旧 \`apps/web/dist\`，或被其他服务替换了页面。` +
            '请重新构建 Web UI，或安装与桌面壳版本匹配的完整包。',
          false,
          true,
        ),
      );
      return;
    }
    await mainWindow.loadURL(BASE_URL);
    startBackendWatch();
    return;
  }
  await mainWindow.loadURL(
    statusPage(
      'Web UI 资源缺失或端口被占用',
      `127.0.0.1:${PORT} 响应了请求，但它不是完整的 CryptaLoom 工作台。` +
        `请确认端口未被其他服务占用，并安装与桌面壳 ${APP_VERSION} 匹配、包含 Web 资源的完整包。`,
      false,
      true,
    ),
  );
}

function stopBackendWatch() {
  if (backendWatchTimer) {
    clearInterval(backendWatchTimer);
    backendWatchTimer = null;
  }
  backendHealthMisses = 0;
}

function startBackendWatch() {
  stopBackendWatch();
  if (quitting || !mainWindow || mainWindow.isDestroyed()) return;
  backendWatchTimer = setInterval(async () => {
    if (quitting || bootInProgress || !mainWindow || mainWindow.isDestroyed()) return;
    if (!mainWindow.webContents.getURL().startsWith(BASE_URL)) return;
    const health = await healthInfo();
    if (health !== null && health.version === APP_VERSION) {
      backendHealthMisses = 0;
      return;
    }
    backendHealthMisses += 1;
    if (backendHealthMisses < 2) return;
    backendHealthMisses = 0;
    stopBackendWatch();
    log('backend health lost');
    await loadStatusPage(
      '本地服务连接中断',
      `桌面壳连续两次没有收到 127.0.0.1:${PORT} 的健康响应。\n\n` +
        '本地服务可能已经停止，或端口被其他进程占用。请点击“重新尝试”重新连接。',
      true,
    );
  }, 10_000);
  backendWatchTimer.unref?.();
}

async function boot() {
  if (bootInProgress) return;
  bootInProgress = true;
  stopBackendWatch();
  try {
    if (PORT_ERROR) {
      const url = statusPage(
        '端口配置无效',
        `${PORT_ERROR}\n\n请修改 CRYPTALOOM_PORT 后重新启动桌面端。当前端口没有启动本地服务。`,
        false,
        false,
      );
      if (!mainWindow) createWindow(url);
      else await mainWindow.loadURL(url);
      return;
    }

    const devUrl = process.env.CRYPTALOOM_DESKTOP_URL;
    if (devUrl) {
      if (!mainWindow) createWindow(devUrl);
      else await mainWindow.loadURL(devUrl);
      return;
    }

    const loadingUrl = statusPage('正在启动本地服务…', '', true);
    if (!mainWindow) createWindow(loadingUrl);
    else await mainWindow.loadURL(loadingUrl);

    const result = await ensureBackend();
    if (!mainWindow) return;
    if (!result.ok) {
      await mainWindow.loadURL(
        statusPage('无法启动 CryptaLoom 本地服务', result.message, false, true),
      );
      return;
    }
    await showApp();
  } catch (error) {
    log('boot failed', error instanceof Error ? error.stack || error.message : String(error));
    if (mainWindow && !mainWindow.isDestroyed()) {
      try {
        await mainWindow.loadURL(
          statusPage(
            'CryptaLoom 启动失败',
            `${String(error?.message ?? error)}\n\n请查看日志或使用“重新尝试”。`,
            false,
            true,
          ),
        );
      } catch (loadError) {
        log('cannot show boot error page', loadError?.message ?? loadError);
      }
      return;
    }
    try {
      await dialog.showMessageBox({
        type: 'error',
        title: 'CryptaLoom 启动失败',
        message: '无法创建桌面窗口',
        detail: String(error?.message ?? error),
      });
    } catch {
      // The failure is already in the desktop log.
    }
  } finally {
    bootInProgress = false;
  }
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
    if (!mainWindow) {
      void boot();
      return;
    }
    if (mainWindow.isMinimized()) mainWindow.restore();
    if (!mainWindow.isVisible()) mainWindow.show();
    mainWindow.focus();
  });

  app.whenReady().then(() => {
    installMenu();
    installIpc();
    createTray();
    if (!process.env.CRYPTALOOM_DESKTOP_URL) installCsp();
    void boot();
    if (!process.env.CRYPTALOOM_DESKTOP_URL) {
      // Check once in the background; only a newer release opens a dialog.
      const timer = setTimeout(() => void checkForUpdates(false), 3_000);
      timer.unref?.();
    }
    app.on('activate', () => {
      if (BrowserWindow.getAllWindows().length === 0) void boot();
      else showMainWindow();
    });
  });

  app.on('before-quit', () => {
    if (quitting) return;
    quitting = true;
    stopBackendWatch();
    saveWindowState();
    stopBackend();
    if (tray) {
      tray.destroy();
      tray = null;
    }
  });

  app.on('window-all-closed', () => {
    stopBackend();
    if (process.platform !== 'darwin') app.quit();
  });
}
