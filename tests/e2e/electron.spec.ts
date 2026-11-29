import { _electron as electron, expect, test } from '@playwright/test';
import { existsSync, mkdtempSync, readFileSync, rmSync } from 'node:fs';
import { createServer } from 'node:http';
import { createServer as createNetServer } from 'node:net';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';

const SHELL_VERSION = (
  JSON.parse(readFileSync(resolve('.', 'apps/desktop/package.json'), 'utf8')) as {
    version: string;
  }
).version;
const UI_VERSION = (
  JSON.parse(readFileSync(resolve('.', 'apps/web/package.json'), 'utf8')) as { version: string }
).version;

test.skip(
  !process.env.CRYPTALOOM_E2E_ELECTRON,
  'set CRYPTALOOM_E2E_ELECTRON=1 to launch the real Electron shell',
);

function freePort(): Promise<number> {
  return new Promise((resolvePort, reject) => {
    const server = createNetServer();
    server.once('error', reject);
    server.listen(0, '127.0.0.1', () => {
      const address = server.address();
      const port = typeof address === 'object' && address ? address.port : 0;
      server.close(() => resolvePort(port));
    });
  });
}

function e2eUserData(): string {
  return mkdtempSync(join(tmpdir(), 'cryptaloom-electron-e2e-'));
}

function removeUserData(path: string): void {
  try {
    rmSync(path, { recursive: true, force: true, maxRetries: 5, retryDelay: 100 });
  } catch {
    // Chromium may briefly hold a cache file; the temp directory is disposable.
  }
}

test('Electron shell loads the marked UI and exposes the desktop bridge', async () => {
  const userData = e2eUserData();
  const fixturePort = process.env.CRYPTALOOM_E2E_PORT;
  if (!fixturePort) throw new Error('CRYPTALOOM_E2E_PORT is required for the Electron E2E suite');
  const app = await electron.launch({
    args: [resolve('.', 'apps/desktop')],
    env: {
      ...process.env,
      CRYPTALOOM_PORT: fixturePort,
      CRYPTALOOM_DESKTOP_USER_DATA: userData,
      CRYPTALOOM_BIN:
        process.env.CRYPTALOOM_E2E_CLI ?? resolve('.', '.venv/Scripts/cryptaloom.exe'),
    },
  });
  try {
    const page = await app.firstWindow();
    await page.waitForURL(`http://127.0.0.1:${fixturePort}/`);
    await expect(page.locator('meta[name="cryptaloom-ui"]')).toHaveCount(1);
    await expect(page.locator('meta[name="cryptaloom-ui-version"]')).toHaveAttribute(
      'content',
      UI_VERSION,
    );
    await expect(page).toHaveTitle(/CryptaLoom/);

    const projects = await page.evaluate(async () => {
      const response = await fetch('/api/projects');
      return (await response.json()) as Array<{ name?: string }>;
    });
    expect(projects.some((project) => project.name === '[FIXTURE] v05-playwright')).toBe(true);

    const bridge = await page.evaluate(() => {
      const desktop = (
        window as Window & {
          cryptaloomDesktop?: {
            apiBaseUrl: string;
            platform: string;
            chooseDirectory?: unknown;
            quit?: unknown;
            runtimeInfo?: unknown;
            showAbout?: unknown;
            openHelp?: unknown;
            checkUpdates?: unknown;
          };
        }
      ).cryptaloomDesktop;
      return desktop
        ? {
            apiBaseUrl: desktop.apiBaseUrl,
            platform: desktop.platform,
            chooseDirectory: typeof desktop.chooseDirectory,
            quit: typeof desktop.quit,
            runtimeInfo: typeof desktop.runtimeInfo,
            showAbout: typeof desktop.showAbout,
            openHelp: typeof desktop.openHelp,
            checkUpdates: typeof desktop.checkUpdates,
          }
        : null;
    });
    expect(bridge).toEqual({
      apiBaseUrl: `http://127.0.0.1:${fixturePort}/api`,
      platform: 'win32',
      chooseDirectory: 'function',
      quit: 'function',
      runtimeInfo: 'function',
      showAbout: 'function',
      openHelp: 'function',
      checkUpdates: 'function',
    });

    const runtime = await page.evaluate(() => {
      const desktop = (
        window as Window & {
          cryptaloomDesktop?: {
            runtimeInfo?: () => Promise<{
              appVersion: string;
              backendOwned: boolean;
              port: number;
            }>;
          };
        }
      ).cryptaloomDesktop;
      return desktop?.runtimeInfo?.() ?? null;
    });
    expect(runtime).toEqual({
      appVersion: SHELL_VERSION,
      backendOwned: false,
      port: Number(fixturePort),
    });

    await app.evaluate(({ BrowserWindow }) => {
      const window = BrowserWindow.getAllWindows()[0];
      if (window?.isMaximized()) window.unmaximize();
    });
    const bounds = await app.evaluate(({ BrowserWindow }) =>
      BrowserWindow.getAllWindows()[0]?.getBounds(),
    );
    expect(bounds?.width).toBeGreaterThanOrEqual(960);
    expect(bounds?.height).toBeGreaterThanOrEqual(640);

    await page.goto(`http://127.0.0.1:${fixturePort}/#/settings`);
    await page.waitForLoadState('domcontentloaded');
    await page.getByRole('button', { name: '下载数据备份', exact: true }).waitFor();
    await page.screenshot({ path: resolve('build', 'ui-electron-v12-settings.png') });

    await page.evaluate(() => {
      const desktop = (window as Window & { cryptaloomDesktop?: { openHelp?: () => void } })
        .cryptaloomDesktop;
      desktop?.openHelp?.();
    });
    await expect
      .poll(() =>
        app.evaluate(({ BrowserWindow }) =>
          BrowserWindow.getAllWindows().map((window) => window.getTitle()),
        ),
      )
      .toContain('CryptaLoom 使用帮助');
    await app.evaluate(({ BrowserWindow }) => {
      BrowserWindow.getAllWindows()
        .find((window) => window.getTitle() === 'CryptaLoom 使用帮助')
        ?.close();
    });
    await expect
      .poll(() => app.evaluate(({ BrowserWindow }) => BrowserWindow.getAllWindows().length))
      .toBe(1);

    const mainHidden = await app.evaluate(({ BrowserWindow }, origin) => {
      const window = BrowserWindow.getAllWindows().find(
        (candidate) =>
          !candidate.isDestroyed() && candidate.webContents.getURL().startsWith(origin),
      );
      window?.close();
      return window?.isVisible();
    }, `http://127.0.0.1:${fixturePort}`);
    expect(mainHidden).toBe(false);
    expect(existsSync(join(userData, 'window-state.json'))).toBe(true);

    const closed = app.waitForEvent('close');
    await page.evaluate(() => {
      const desktop = (window as Window & { cryptaloomDesktop?: { quit: () => void } })
        .cryptaloomDesktop;
      desktop?.quit();
    });
    await closed;
  } finally {
    await app.close();
    removeUserData(userData);
  }
});

test('Electron reports an invalid CRYPTALOOM_PORT instead of hanging', async () => {
  const userData = e2eUserData();
  const app = await electron.launch({
    args: [resolve('.', 'apps/desktop')],
    env: {
      ...process.env,
      CRYPTALOOM_PORT: '99999',
      CRYPTALOOM_DESKTOP_USER_DATA: userData,
      CRYPTALOOM_BIN:
        process.env.CRYPTALOOM_E2E_CLI ?? resolve('.', '.venv/Scripts/cryptaloom.exe'),
    },
  });
  try {
    const page = await app.firstWindow();
    await expect(page).toHaveTitle(/端口配置无效/);
    await expect(page.getByText(/不是有效端口/)).toBeVisible();
    await expect(page.getByText(/当前端口没有启动本地服务/)).toBeVisible();
  } finally {
    await app.close();
    removeUserData(userData);
  }
});

test('Electron reloads after a renderer crash', async () => {
  const userData = e2eUserData();
  const fixturePort = process.env.CRYPTALOOM_E2E_PORT;
  if (!fixturePort) throw new Error('CRYPTALOOM_E2E_PORT is required for the Electron E2E suite');
  const app = await electron.launch({
    args: [resolve('.', 'apps/desktop')],
    env: {
      ...process.env,
      CRYPTALOOM_PORT: fixturePort,
      CRYPTALOOM_DESKTOP_USER_DATA: userData,
      CRYPTALOOM_BIN:
        process.env.CRYPTALOOM_E2E_CLI ?? resolve('.', '.venv/Scripts/cryptaloom.exe'),
    },
  });
  try {
    const page = await app.firstWindow();
    await page.waitForURL(`http://127.0.0.1:${fixturePort}/`);
    await app.evaluate(({ BrowserWindow }) => {
      BrowserWindow.getAllWindows()[0].webContents.forcefullyCrashRenderer();
    });
    await expect
      .poll(
        () =>
          app.evaluate(({ BrowserWindow }) => {
            const window = BrowserWindow.getAllWindows()[0];
            return window?.webContents.isCrashed() ?? true;
          }),
        { timeout: 10_000 },
      )
      .toBe(false);
    const state = await app.evaluate(({ BrowserWindow }) => {
      const window = BrowserWindow.getAllWindows()[0];
      return { title: window.webContents.getTitle(), url: window.webContents.getURL() };
    });
    expect(state.url).toBe(`http://127.0.0.1:${fixturePort}/`);
    expect(state.title).toMatch(/CryptaLoom/);
  } finally {
    await app.close();
    removeUserData(userData);
  }
});

test('Electron downloads a scan report from the local shell', async () => {
  const userData = e2eUserData();
  const fixturePort = process.env.CRYPTALOOM_E2E_PORT;
  if (!fixturePort) throw new Error('CRYPTALOOM_E2E_PORT is required for the Electron E2E suite');
  const origin = `http://127.0.0.1:${fixturePort}`;
  const app = await electron.launch({
    args: [resolve('.', 'apps/desktop')],
    env: {
      ...process.env,
      CRYPTALOOM_PORT: fixturePort,
      CRYPTALOOM_DESKTOP_USER_DATA: userData,
      CRYPTALOOM_BIN:
        process.env.CRYPTALOOM_E2E_CLI ?? resolve('.', '.venv/Scripts/cryptaloom.exe'),
    },
  });
  try {
    const page = await app.firstWindow();
    await page.waitForURL(`${origin}/`);
    const scanId = await page.evaluate(async (base) => {
      const response = await fetch(`${base}/api/scans?limit=50`);
      const scans = (await response.json()) as Array<{ scan_id: string }>;
      return scans[0]?.scan_id ?? '';
    }, origin);
    expect(scanId).not.toBe('');

    await page.goto(`${origin}/#/scans`);
    await page.getByRole('button', { name: '详情' }).first().click();
    const download = app.evaluate(
      ({ session }) =>
        new Promise<string>((resolveDownload) => {
          session.defaultSession.once('will-download', (_event, item) => {
            resolveDownload(item.getFilename());
          });
        }),
    );
    await page.getByRole('link', { name: 'JSON 报告' }).click();
    expect(await download).toBe(`cryptaloom-${scanId}.json`);
  } finally {
    await app.close();
    removeUserData(userData);
  }
});

test('Electron asks before quitting while a scan is active', async () => {
  const userData = e2eUserData();
  const port = await freePort();
  const server = createServer((request, response) => {
    if (request.url === '/api/health') {
      response.writeHead(200, { 'content-type': 'application/json' });
      response.end(
        JSON.stringify({
          status: 'ok',
          service: 'cryptaloom',
          version: SHELL_VERSION,
          py_version: 'test',
          schema_version: 9,
        }),
      );
      return;
    }
    if (request.url?.startsWith('/api/scans')) {
      response.writeHead(200, { 'content-type': 'application/json' });
      response.end(JSON.stringify([{ scan_id: 'scn_active', status: 'running' }]));
      return;
    }
    if (request.url === '/') {
      response.writeHead(200, { 'content-type': 'text/html' });
      response.end(
        '<html><head><meta name="cryptaloom-ui" content="1">' +
          `<meta name="cryptaloom-ui-version" content="${UI_VERSION}">` +
          '<title>CryptaLoom test</title></head><body>fake</body></html>',
      );
      return;
    }
    response.writeHead(404);
    response.end();
  });
  await new Promise<void>((resolveListen) => server.listen(port, '127.0.0.1', resolveListen));
  const app = await electron.launch({
    args: [resolve('.', 'apps/desktop')],
    env: {
      ...process.env,
      CRYPTALOOM_PORT: String(port),
      CRYPTALOOM_DESKTOP_USER_DATA: userData,
      CRYPTALOOM_BIN:
        process.env.CRYPTALOOM_E2E_CLI ?? resolve('.', '.venv/Scripts/cryptaloom.exe'),
    },
  });
  try {
    const page = await app.firstWindow();
    await page.waitForURL(`http://127.0.0.1:${port}/`);
    await app.evaluate(({ dialog }) => {
      const holder = globalThis as unknown as { __quitPrompt: unknown };
      dialog.showMessageBox = (async (...args: unknown[]) => {
        holder.__quitPrompt = args.at(-1);
        return { response: 1, checkboxChecked: false };
      }) as typeof dialog.showMessageBox;
    });
    const accepted = await page.evaluate(() =>
      (
        window as unknown as { cryptaloomDesktop?: { quit?: () => Promise<boolean> } }
      ).cryptaloomDesktop?.quit?.(),
    );
    expect(accepted).toBe(false);
    const prompt = await app.evaluate(
      () => (globalThis as unknown as { __quitPrompt?: { message?: string } }).__quitPrompt,
    );
    expect(prompt?.message).toContain('1 个排队或运行中的扫描');
  } finally {
    await app.close();
    server.close();
    removeUserData(userData);
  }
});

test('Electron refuses a stale Web UI build for the matching CLI', async () => {
  const userData = e2eUserData();
  const port = await freePort();
  const server = createServer((request, response) => {
    if (request.url === '/api/health') {
      response.writeHead(200, { 'Content-Type': 'application/json' });
      response.end(
        JSON.stringify({
          status: 'ok',
          service: 'cryptaloom',
          version: SHELL_VERSION,
          py_version: '3.14.0',
          platform: 'test',
          data_dir: '/tmp',
          db_path: '/tmp/cryptaloom.sqlite3',
          schema_version: 9,
        }),
      );
      return;
    }
    if (request.url === '/') {
      response.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8' });
      response.end(
        '<!doctype html><html><head><meta name="cryptaloom-ui" content="1">' +
          '<meta name="cryptaloom-ui-version" content="0.9.0"></head><body>old build</body></html>',
      );
      return;
    }
    response.writeHead(404);
    response.end();
  });
  await new Promise<void>((resolveListen) => server.listen(port, '127.0.0.1', resolveListen));
  const app = await electron.launch({
    args: [resolve('.', 'apps/desktop')],
    env: {
      ...process.env,
      CRYPTALOOM_PORT: String(port),
      CRYPTALOOM_DESKTOP_USER_DATA: userData,
      CRYPTALOOM_BIN:
        process.env.CRYPTALOOM_E2E_CLI ?? resolve('.', '.venv/Scripts/cryptaloom.exe'),
    },
  });
  try {
    const page = await app.firstWindow();
    await expect(page).toHaveTitle(/Web UI 版本不一致/);
    await expect(page.getByText(`桌面壳版本 ${SHELL_VERSION}`)).toBeVisible();
    await expect(page.getByText(/0\.9\.0/)).toBeVisible();
    await expect(page.getByRole('link', { name: '重新尝试' })).toBeVisible();
  } finally {
    await app.close();
    await new Promise<void>((resolveClose, rejectClose) =>
      server.close((error) => (error ? rejectClose(error) : resolveClose())),
    );
    removeUserData(userData);
  }
});

test('Electron refuses a version-mismatched local service and offers retry', async () => {
  const userData = e2eUserData();
  const port = await freePort();
  const server = createServer((request, response) => {
    if (request.url === '/api/health') {
      response.writeHead(200, { 'Content-Type': 'application/json' });
      response.end(
        JSON.stringify({
          status: 'ok',
          service: 'cryptaloom',
          version: '9.9.9-fake',
          py_version: '3.14.0',
          platform: 'test',
          data_dir: '/tmp',
          db_path: '/tmp/cryptaloom.sqlite3',
          schema_version: 9,
        }),
      );
      return;
    }
    response.writeHead(404);
    response.end();
  });
  await new Promise<void>((resolveListen) => server.listen(port, '127.0.0.1', resolveListen));
  const app = await electron.launch({
    args: [resolve('.', 'apps/desktop')],
    env: {
      ...process.env,
      CRYPTALOOM_PORT: String(port),
      CRYPTALOOM_DESKTOP_USER_DATA: userData,
      CRYPTALOOM_BIN:
        process.env.CRYPTALOOM_E2E_CLI ?? resolve('.', '.venv/Scripts/cryptaloom.exe'),
    },
  });
  try {
    const page = await app.firstWindow();
    await expect(page).toHaveTitle(/无法启动 CryptaLoom/);
    await expect(page.getByText(`桌面壳版本为 ${SHELL_VERSION}`)).toBeVisible();
    await expect(page.getByText(/9\.9\.9-fake/)).toBeVisible();
    await expect(page.getByRole('link', { name: '重新尝试' })).toBeVisible();
    await expect(page.getByRole('link', { name: '打开帮助' })).toBeVisible();
  } finally {
    await app.close();
    await new Promise<void>((resolveClose, rejectClose) =>
      server.close((error) => (error ? rejectClose(error) : resolveClose())),
    );
    removeUserData(userData);
  }
});

test('Electron renders the shared function impact panel and opens its asset', async () => {
  const userData = e2eUserData();
  const fixturePort = process.env.CRYPTALOOM_E2E_PORT;
  if (!fixturePort) throw new Error('CRYPTALOOM_E2E_PORT is required for the Electron E2E suite');
  const app = await electron.launch({
    args: [resolve('.', 'apps/desktop')],
    env: {
      ...process.env,
      CRYPTALOOM_PORT: fixturePort,
      CRYPTALOOM_DESKTOP_USER_DATA: userData,
      CRYPTALOOM_BIN:
        process.env.CRYPTALOOM_E2E_CLI ?? resolve('.', '.venv/Scripts/cryptaloom.exe'),
    },
  });
  try {
    const page = await app.firstWindow();
    await page.waitForURL(`http://127.0.0.1:${fixturePort}/`);
    await page.goto(`http://127.0.0.1:${fixturePort}/#/graph`);
    await expect(page.getByRole('heading', { name: '依赖关系图', exact: true })).toBeVisible();
    await page.getByLabel('图项目').selectOption({ label: '[FIXTURE] v05-playwright' });
    await page.getByLabel('按节点类型过滤').selectOption('function');

    await page.getByRole('button', { name: '展开节点 app.chain_01' }).click();
    await expect(page.getByText('python / function', { exact: true })).toBeVisible();
    await expect(page.getByText('签名摘要', { exact: true })).toBeVisible();
    await expect(page.getByText('参数数量', { exact: true })).toBeVisible();

    const impactPanel = page.locator('.panel--inset');
    for (const name of ['查看调用者', '查看被调用者', '查看双向影响']) {
      await expect(impactPanel.getByRole('button', { name })).toBeVisible();
    }
    await impactPanel.getByRole('button', { name: '查看被调用者' }).click();
    await expect(impactPanel.getByRole('button', { name: '查看被调用者' })).toHaveAttribute(
      'aria-pressed',
      'true',
    );
    await expect(impactPanel.getByText(/调用边 2 条/)).toBeVisible();
    await expect(impactPanel.getByText(/资产边 1 条/)).toBeVisible();
    await impactPanel
      .getByRole('link', { name: /打开资产/ })
      .first()
      .click();
    await expect(page.getByRole('heading', { name: '密码资产', exact: true })).toBeVisible();
    await expect(page.getByRole('dialog')).toBeVisible();
  } finally {
    await app.close();
    removeUserData(userData);
  }
});
