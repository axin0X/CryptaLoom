import { expect, test } from '@playwright/test';
import { readFile } from 'node:fs/promises';
import { mkdtemp, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

interface FixtureProject {
  project_id: string;
  name: string;
  scan_config: Record<string, unknown>;
}

async function fixtureProject(page: import('@playwright/test').Page): Promise<FixtureProject> {
  const response = await page.request.get('/api/projects');
  expect(response.ok()).toBeTruthy();
  const projects = (await response.json()) as FixtureProject[];
  const fixture = projects.find((project) => project.name === '[FIXTURE] v05-playwright');
  expect(fixture).toBeTruthy();
  if (!fixture) throw new Error('fixture project is missing');
  return fixture;
}

test('1320 desktop width keeps the asset table inside the content column', async ({ page }) => {
  await page.setViewportSize({ width: 1320, height: 880 });
  await page.goto('/#/assets');
  await page.getByLabel('资产项目').selectOption({ label: '[FIXTURE] v05-playwright' });
  await expect(page.locator('.asset-table tbody tr')).toHaveCount(10);

  const metrics = await page.locator('.table-scroll').evaluate((element) => ({
    clientWidth: element.clientWidth,
    scrollWidth: element.scrollWidth,
  }));
  expect(metrics.scrollWidth).toBeLessThanOrEqual(metrics.clientWidth + 1);
  await expect(page.getByLabel('全局项目')).toBeVisible();
  await expect(page.getByLabel('每页资产数量')).toBeVisible();
});

test('one global project selection carries across assessment pages', async ({ page }) => {
  const fixture = await fixtureProject(page);
  await page.goto('/#/projects');
  await page.getByLabel('全局项目').selectOption({ label: '[FIXTURE] v05-playwright' });
  await page.getByRole('button', { name: '资产', exact: true }).click();

  await expect(page.getByLabel('资产项目')).toHaveValue(fixture.project_id);
  await page.getByRole('button', { name: 'PQC 评估', exact: true }).click();
  await expect(page.getByLabel('PQC 评估项目')).toHaveValue(fixture.project_id);
  await page.getByRole('button', { name: '迁移验证', exact: true }).click();
  await expect(page.getByLabel('验证项目')).toHaveValue(fixture.project_id);
});

test('per-project scan configuration is editable from the project row', async ({ page }) => {
  const fixture = await fixtureProject(page);
  await page.goto('/#/projects');
  await page.getByRole('button', { name: '配置', exact: true }).first().click();
  const dialog = page.getByRole('dialog');
  await expect(dialog.getByRole('heading', { name: '项目扫描配置' })).toBeVisible();
  await dialog.getByLabel('最大目录深度').fill('32');
  await dialog.getByRole('button', { name: '保存配置', exact: true }).click();

  await expect(page.getByText(/已更新 .* 的扫描配置/)).toBeVisible();
  const projects = (await (await page.request.get('/api/projects')).json()) as FixtureProject[];
  expect(projects.find((project) => project.project_id === fixture.project_id)?.scan_config).toMatchObject(
    { max_depth: 32 },
  );

  await page.request.put(`/api/projects/${fixture.project_id}/scan-config`, {
    data: { scan_config: fixture.scan_config },
  });
});

test('a project can be added and deleted without scanning', async ({ page }) => {
  const directory = await mkdtemp(join(tmpdir(), 'cryptaloom-e2e-project-'));
  try {
    await page.goto('/#/projects');
    await page.getByLabel(/项目目录/).fill(directory);
    await page.getByLabel('显示名称（可选）').fill('E2E disposable project');
    await page.getByRole('button', { name: '添加项目', exact: true }).click();
    await expect(page.getByText(/已添加项目 E2E disposable project/)).toBeVisible();

    await expect(page.locator('tbody').getByText('E2E disposable project')).toBeVisible();
    page.once('dialog', (dialog) => void dialog.accept());
    await page
      .locator('tbody tr')
      .filter({ hasText: 'E2E disposable project' })
      .getByRole('button', { name: '删除', exact: true })
      .click();

    await expect(page.getByText(/已删除 E2E disposable project/)).toBeVisible();
    await expect(page.locator('tbody').getByText('E2E disposable project')).toHaveCount(0);
  } finally {
    await rm(directory, { recursive: true, force: true });
  }
});

test('settings downloads a SQLite backup and reports confirmation boundaries', async ({ page }) => {
  await page.goto('/#/settings');
  const downloadPromise = page.waitForEvent('download');
  await page.getByRole('button', { name: '下载数据备份', exact: true }).click();
  const download = await downloadPromise;
  expect(download.suggestedFilename()).toMatch(/cryptaloom-backup-.*\.sqlite3/);
  const path = await download.path();
  expect(path).not.toBeNull();
  const header = (await readFile(path!, { encoding: 'utf8', flag: 'r' })).slice(0, 15);
  expect(header).toContain('SQLite format 3');

  await expect(page.getByRole('button', { name: '关闭本地服务', exact: true })).toBeVisible();
  await expect(page.getByRole('button', { name: '退出桌面应用', exact: true })).toHaveCount(0);
});

test('theme bootstrap applies a stored theme before React mounts', async ({ page }) => {
  await page.goto('/#/settings');
  await page.evaluate(() => window.localStorage.setItem('cryptaloom.theme', 'dark'));
  await page.reload({ waitUntil: 'domcontentloaded' });
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark');

  await page.getByLabel('切换到浅色主题').click();
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'light');
  await page.reload({ waitUntil: 'domcontentloaded' });
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'light');
});

test('asset drawer traps focus, closes on Escape and restores the trigger', async ({ page }) => {
  await page.goto('/#/assets');
  await page.getByLabel('资产项目').selectOption({ label: '[FIXTURE] v05-playwright' });
  const trigger = page.locator('.asset-table tbody tr').first().getByRole('button', { name: '详情' });
  await trigger.focus();
  await trigger.click();

  const drawer = page.getByRole('dialog');
  await expect(drawer).toBeVisible();
  expect(await page.evaluate(() => Boolean(document.activeElement?.closest('.drawer')))).toBe(true);

  await page.keyboard.press('Tab');
  expect(await page.evaluate(() => Boolean(document.activeElement?.closest('.drawer')))).toBe(true);

  await page.keyboard.press('Escape');
  await expect(drawer).toBeHidden();
  await expect(trigger).toBeFocused();
});
