import { _electron as electron, expect, test } from '@playwright/test';
import { resolve } from 'node:path';

test.skip(
  !process.env.CRYPTALOOM_E2E_ELECTRON,
  'set CRYPTALOOM_E2E_ELECTRON=1 to launch the real Electron shell',
);

test('Electron shell loads the marked UI and exposes the desktop bridge', async () => {
  const app = await electron.launch({
    args: [resolve('.', 'apps/desktop')],
    env: {
      ...process.env,
      CRYPTALOOM_BIN:
        process.env.CRYPTALOOM_E2E_CLI ??
        resolve('.', '.venv/Scripts/cryptaloom.exe'),
    },
  });
  try {
    const page = await app.firstWindow();
    await page.waitForURL('http://127.0.0.1:8765/');
    await expect(page.locator('meta[name="cryptaloom-ui"]')).toHaveCount(1);
    await expect(page).toHaveTitle(/CryptaLoom/);

    const bridge = await page.evaluate(() => {
      const desktop = (
        window as Window & {
          cryptaloomDesktop?: {
            apiBaseUrl: string;
            platform: string;
            chooseDirectory?: unknown;
            quit?: unknown;
          };
        }
      ).cryptaloomDesktop;
      return desktop
        ? {
            apiBaseUrl: desktop.apiBaseUrl,
            platform: desktop.platform,
            chooseDirectory: typeof desktop.chooseDirectory,
            quit: typeof desktop.quit,
          }
        : null;
    });
    expect(bridge).toEqual({
      apiBaseUrl: 'http://127.0.0.1:8765/api',
      platform: 'win32',
      chooseDirectory: 'function',
      quit: 'function',
    });

    const bounds = await app.evaluate(({ BrowserWindow }) =>
      BrowserWindow.getAllWindows()[0]?.getBounds(),
    );
    expect(bounds?.width).toBeGreaterThanOrEqual(1320);
    expect(bounds?.width).toBeLessThanOrEqual(1322);
    expect(bounds?.height).toBeGreaterThanOrEqual(880);
    expect(bounds?.height).toBeLessThanOrEqual(882);

    await page.goto('http://127.0.0.1:8765/#/settings');
    await page.waitForLoadState('domcontentloaded');
    await page.getByRole('button', { name: '下载数据备份', exact: true }).waitFor();
    await page.screenshot({ path: resolve('build', 'ui-electron-v12-settings.png') });

    const closed = app.waitForEvent('close');
    await page.evaluate(() => {
      const desktop = (window as Window & { cryptaloomDesktop?: { quit: () => void } })
        .cryptaloomDesktop;
      desktop?.quit();
    });
    await closed;
  } finally {
    await app.close();
  }
});
