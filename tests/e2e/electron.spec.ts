import { _electron as electron, expect, test } from '@playwright/test';
import { existsSync, mkdtempSync, rmSync } from 'node:fs';
import { createServer } from 'node:http';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';

test.skip(
  !process.env.CRYPTALOOM_E2E_ELECTRON,
  'set CRYPTALOOM_E2E_ELECTRON=1 to launch the real Electron shell',
);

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
  const app = await electron.launch({
    args: [resolve('.', 'apps/desktop')],
    env: {
      ...process.env,
      CRYPTALOOM_DESKTOP_USER_DATA: userData,
      CRYPTALOOM_BIN:
        process.env.CRYPTALOOM_E2E_CLI ?? resolve('.', '.venv/Scripts/cryptaloom.exe'),
    },
  });
  try {
    const page = await app.firstWindow();
    await page.waitForURL('http://127.0.0.1:8765/');
    await expect(page.locator('meta[name="cryptaloom-ui"]')).toHaveCount(1);
    await expect(page.locator('meta[name="cryptaloom-ui-version"]')).toHaveAttribute(
      'content',
      '1.2.0',
    );
    await expect(page).toHaveTitle(/CryptaLoom/);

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
      apiBaseUrl: 'http://127.0.0.1:8765/api',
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
    expect(runtime).toEqual({ appVersion: '1.2.0', backendOwned: false, port: 8765 });

    await app.evaluate(({ BrowserWindow }) => {
      const window = BrowserWindow.getAllWindows()[0];
      if (window?.isMaximized()) window.unmaximize();
    });
    const bounds = await app.evaluate(({ BrowserWindow }) =>
      BrowserWindow.getAllWindows()[0]?.getBounds(),
    );
    expect(bounds?.width).toBeGreaterThanOrEqual(960);
    expect(bounds?.height).toBeGreaterThanOrEqual(640);

    await page.goto('http://127.0.0.1:8765/#/settings');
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

    const mainHidden = await app.evaluate(({ BrowserWindow }) => {
      const window = BrowserWindow.getAllWindows().find(
        (candidate) =>
          !candidate.isDestroyed() &&
          candidate.webContents.getURL().startsWith('http://127.0.0.1:8765'),
      );
      window?.close();
      return window?.isVisible();
    });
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

test('Electron refuses a stale Web UI build for the matching CLI', async () => {
  const userData = e2eUserData();
  const server = createServer((request, response) => {
    if (request.url === '/api/health') {
      response.writeHead(200, { 'Content-Type': 'application/json' });
      response.end(
        JSON.stringify({
          status: 'ok',
          service: 'cryptaloom',
          version: '1.2.0',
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
  await new Promise<void>((resolveListen) => server.listen(8800, '127.0.0.1', resolveListen));
  const app = await electron.launch({
    args: [resolve('.', 'apps/desktop')],
    env: {
      ...process.env,
      CRYPTALOOM_PORT: '8800',
      CRYPTALOOM_DESKTOP_USER_DATA: userData,
      CRYPTALOOM_BIN:
        process.env.CRYPTALOOM_E2E_CLI ?? resolve('.', '.venv/Scripts/cryptaloom.exe'),
    },
  });
  try {
    const page = await app.firstWindow();
    await expect(page).toHaveTitle(/Web UI 版本不一致/);
    await expect(page.getByText(/桌面壳版本 1\.2\.0/)).toBeVisible();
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
  await new Promise<void>((resolveListen) => server.listen(8799, '127.0.0.1', resolveListen));
  const app = await electron.launch({
    args: [resolve('.', 'apps/desktop')],
    env: {
      ...process.env,
      CRYPTALOOM_PORT: '8799',
      CRYPTALOOM_DESKTOP_USER_DATA: userData,
      CRYPTALOOM_BIN:
        process.env.CRYPTALOOM_E2E_CLI ?? resolve('.', '.venv/Scripts/cryptaloom.exe'),
    },
  });
  try {
    const page = await app.firstWindow();
    await expect(page).toHaveTitle(/无法启动 CryptaLoom/);
    await expect(page.getByText(/桌面壳版本为 1\.2\.0/)).toBeVisible();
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
