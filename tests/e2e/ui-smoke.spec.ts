import { expect, test } from '@playwright/test';
import { mkdir, readFile } from 'node:fs/promises';
import { resolve } from 'node:path';
import process from 'node:process';

/**
 * End-to-end smoke of every CryptaLoom Web page against the isolated
 * `examples/ui-smoke-project` corpus served by tests/e2e/serve_ui_smoke.py.
 *
 * Each test covers the passing path and the blocked path of the feature it
 * owns. The corpus is asserted by the server script before it starts:
 * 8 files, 69 assets (68 confirmed + 1 candidate), 20 needs_review.
 */

test.describe.configure({ mode: 'serial' });

const PROJECT_LABEL = '[SMOKE] ui-smoke';
const SHOTS = resolve(process.cwd(), 'build', 'ui-smoke-shots');

interface ProjectRecord {
  project_id: string;
  name: string;
  root_path: string;
}

async function shot(page: import('@playwright/test').Page, name: string): Promise<void> {
  await mkdir(SHOTS, { recursive: true });
  await page.screenshot({ path: resolve(SHOTS, `${name}.png`), fullPage: true });
}

async function smokeProject(page: import('@playwright/test').Page): Promise<ProjectRecord> {
  const response = await page.request.get('/api/projects');
  expect(response.ok()).toBeTruthy();
  const projects = (await response.json()) as ProjectRecord[];
  const project = projects.find((item) => item.name === PROJECT_LABEL);
  expect(project).toBeTruthy();
  if (!project) throw new Error(`${PROJECT_LABEL} is missing`);
  return project;
}

async function selectSmoke(page: import('@playwright/test').Page, label: string): Promise<void> {
  await page.getByLabel(label).selectOption({ label: PROJECT_LABEL });
}

async function startBackgroundScan(
  page: import('@playwright/test').Page,
  projectId: string,
): Promise<string> {
  const started = await page.request.post(`/api/projects/${projectId}/scans`);
  expect(started.ok()).toBeTruthy();
  const scan = (await started.json()) as { scan_id: string };
  for (let attempt = 0; attempt < 40; attempt += 1) {
    const listed = await page.request.get('/api/scans?limit=50');
    const scans = (await listed.json()) as Array<{ scan_id: string; status: string }>;
    const current = scans.find((item) => item.scan_id === scan.scan_id);
    if (current && current.status !== 'queued' && current.status !== 'running') return scan.scan_id;
    await page.waitForTimeout(500);
  }
  throw new Error(`scan ${scan.scan_id} did not finish`);
}

test('01 总览：汇总全部项目，全局选择器在此页禁用', async ({ page }) => {
  await page.goto('/#/dashboard');
  await expect(page.getByRole('heading', { name: '总览', exact: true })).toBeVisible();

  const projects = page.locator('.stat').filter({ hasText: '扫描项目' });
  await expect(projects).toContainText('1');
  const assets = page.locator('.stat').filter({ hasText: '当前资产（最新检测扫描）' });
  await expect(assets).toContainText('69');
  await expect(page.locator('.stat').filter({ hasText: '待复核（needs_review）' })).toContainText(
    '20',
  );
  await expect(page.locator('.stat').filter({ hasText: '最近扫描' })).toContainText('已完成');

  // Passing path: distributions come from SQLite, not from finding counts.
  await expect(page.getByRole('heading', { name: '按算法统计' })).toBeVisible();
  await expect(page.getByRole('heading', { name: '按用途统计' })).toBeVisible();
  await expect(page.getByRole('heading', { name: '按操作统计' })).toBeVisible();
  await expect(page.getByRole('heading', { name: '按密码库统计' })).toBeVisible();
  // Two scans × 69 findings: detection totals stay separate from assets.
  await expect(
    page.getByText(/原始命中 138 条，其中 confirmed 136、candidate 2、degraded 0/),
  ).toBeVisible();
  await expect(page.getByRole('heading', { name: '统计范围与边界' })).toBeVisible();

  // Blocking path: the global selector must not quietly filter this page.
  const globalSelect = page.getByLabel('全局项目');
  await expect(globalSelect).toBeDisabled();
  await expect(globalSelect).toHaveAttribute('title', /总览汇总全部项目/);

  await page.getByRole('button', { name: '刷新', exact: true }).click();
  await expect(assets).toContainText('69');
  await shot(page, '01-dashboard');
});

test('02 项目：添加被拒（不存在/是文件/重复），添加-编辑-配置-删除可用', async ({ page }) => {
  await page.goto('/#/projects');
  await expect(page.getByRole('heading', { name: '项目', exact: true })).toBeVisible();
  const alert = page.getByRole('alert');

  // Blocking: relative/not existing path.
  await page.getByLabel(/项目目录/).fill('C:\\definitely-not-a-real-directory-20261128');
  await page.getByRole('button', { name: '添加项目', exact: true }).click();
  await expect(alert).toContainText('path does not exist');

  // Blocking: a file is not a project directory.
  await page.getByLabel(/项目目录/).fill(resolve(process.cwd(), 'README.md'));
  await page.getByRole('button', { name: '添加项目', exact: true }).click();
  await expect(alert).toContainText('path is not a directory');

  // Blocking: the corpus root is already registered.
  const smoke = await smokeProject(page);
  await page.getByLabel(/项目目录/).fill(smoke.root_path);
  await page.getByRole('button', { name: '添加项目', exact: true }).click();
  await expect(alert).toContainText('already registered');

  // Empty path is blocked before any request is sent.
  await page.getByLabel(/项目目录/).fill('   ');
  await page.getByRole('button', { name: '添加项目', exact: true }).click();
  await expect(alert).toContainText('请填写项目目录的完整路径');

  // Passing: add a real, unregistered directory.
  const disposable = resolve(process.cwd(), 'examples', 'cbom-demo');
  await page.getByLabel(/项目目录/).fill(disposable);
  await page.getByLabel('显示名称（可选）').fill('冒烟临时项目');
  await page.getByRole('button', { name: '添加项目', exact: true }).click();
  await expect(page.getByText(/已添加项目 冒烟临时项目/)).toBeVisible();
  const row = page.locator('tbody tr').filter({ hasText: '冒烟临时项目' });
  await expect(row).toBeVisible();

  // Passing: rename before any scan; the root path stays editable.
  await row.getByRole('button', { name: '编辑', exact: true }).click();
  const edit = page.getByRole('dialog');
  await expect(edit.getByRole('heading', { name: '项目详情' })).toBeVisible();
  await expect(edit.getByLabel('项目目录（绝对路径）')).toBeEnabled();
  await edit.getByLabel('显示名称').fill('   ');
  await edit.getByRole('button', { name: '保存项目' }).click();
  await expect(edit.getByText('项目名称不能为空。')).toBeVisible();
  await edit.getByLabel('显示名称').fill('冒烟临时项目-改名');
  await edit.getByRole('button', { name: '保存项目' }).click();
  await expect(page.getByText(/已更新项目 冒烟临时项目-改名/)).toBeVisible();

  // Passing: per-project scan config dialog, validated and persisted.
  const renamed = page.locator('tbody tr').filter({ hasText: '冒烟临时项目-改名' });
  await renamed.getByRole('button', { name: '配置', exact: true }).click();
  const config = page.getByRole('dialog');
  await expect(config.getByRole('heading', { name: '项目扫描配置' })).toBeVisible();
  await config.getByLabel('最大目录深度').fill('32');
  await config.getByRole('button', { name: '保存配置' }).click();
  await expect(page.getByText(/已更新 .* 的扫描配置/)).toBeVisible();

  // Blocking: a scanned project locks its root path.
  const smokeRow = page.locator('tbody tr').filter({ hasText: PROJECT_LABEL });
  await smokeRow.getByRole('button', { name: '编辑', exact: true }).click();
  const locked = page.getByRole('dialog');
  await expect(locked.getByText(/已有扫描，根路径不可变更/)).toBeVisible();
  await expect(locked.getByLabel('项目目录（绝对路径）')).toBeDisabled();
  await locked.getByRole('button', { name: '取消', exact: true }).click();

  // Config dialog closes on Escape and keeps focus management.
  await smokeRow.getByRole('button', { name: '配置', exact: true }).click();
  await expect(page.getByRole('dialog')).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(page.getByRole('dialog')).toBeHidden();

  await shot(page, '02-projects');

  // Passing: delete needs confirmation; dismissing keeps the project.
  page.once('dialog', (dialog) => void dialog.dismiss());
  await renamed.getByRole('button', { name: '删除', exact: true }).click();
  await expect(renamed).toBeVisible();
  page.once('dialog', (dialog) => void dialog.accept());
  await renamed.getByRole('button', { name: '删除', exact: true }).click();
  await expect(page.getByText(/已删除 冒烟临时项目-改名/)).toBeVisible();
  await expect(page.locator('tbody tr').filter({ hasText: '冒烟临时项目-改名' })).toHaveCount(0);
  // Deleting the selected project clears the global selection.
  await expect(page.getByLabel('全局项目')).toHaveValue('');
});

test('03 资产：筛选/排序/分页/半选/批量复核/抽屉/导出/深链', async ({ page }) => {
  await page.goto('/#/assets');
  await expect(page.getByRole('heading', { name: '密码资产', exact: true })).toBeVisible();
  await selectSmoke(page, '资产项目');
  await expect(page.getByText(/是测试 fixture/)).toBeVisible();
  const rows = page.locator('.asset-table tbody tr');
  await expect(rows).toHaveCount(10);
  await expect(page.getByText(/匹配 69 项/)).toBeVisible();
  await expect(page.getByText(/显示 1–10/)).toBeVisible();

  // Search and each filter narrows the real snapshot.
  await page.getByLabel('搜索资产').fill('md5');
  await page.getByRole('button', { name: '查询', exact: true }).click();
  await expect(page.getByText(/匹配 8 项/)).toBeVisible();
  await page.getByLabel('搜索资产').fill('');
  await page.getByRole('button', { name: '查询', exact: true }).click();
  await expect(page.getByText(/匹配 69 项/)).toBeVisible();

  await page.getByLabel('按算法筛选').selectOption('rsa');
  await expect(page.getByText(/匹配 12 项/)).toBeVisible();
  await page.getByLabel('按算法筛选').selectOption('');
  await page.getByLabel('按用途筛选').selectOption('message_digest');
  await expect(page.getByText(/匹配 17 项/)).toBeVisible();
  await page.getByLabel('按用途筛选').selectOption('');
  await page.getByLabel('按操作筛选').selectOption('hash');
  await expect(page.getByText(/匹配 13 项/)).toBeVisible();
  await page.getByLabel('按操作筛选').selectOption('');
  await page.getByLabel('按密码库筛选').selectOption('cryptography');
  await expect(page.getByText(/匹配 31 项/)).toBeVisible();
  await page.getByLabel('按密码库筛选').selectOption('java.jca');
  await expect(page.getByText(/匹配 20 项/)).toBeVisible();
  await page.getByLabel('按密码库筛选').selectOption('');
  await page.getByLabel('按置信度筛选').selectOption('C1');
  await expect(page.getByText(/匹配 1 项/)).toBeVisible();
  await page.getByLabel('按置信度筛选').selectOption('');
  await page.getByLabel('按发现状态筛选').selectOption('candidate');
  await expect(page.getByText(/匹配 1 项/)).toBeVisible();
  await page.getByLabel('按发现状态筛选').selectOption('');
  await page.getByLabel('按复核状态筛选').selectOption('needs_review');
  await expect(page.getByText(/匹配 20 项/)).toBeVisible();
  await page.getByLabel('按复核状态筛选').selectOption('');

  // Sorting and page sizes.
  await page.getByLabel('资产排序').selectOption('algorithm');
  const orderToggle = page.getByRole('button', { name: '升序', exact: true });
  await orderToggle.click();
  await expect(page.getByRole('button', { name: '降序', exact: true })).toBeVisible();
  await page.getByRole('button', { name: '降序', exact: true }).click();
  await expect(page.getByRole('button', { name: '升序', exact: true })).toBeVisible();

  await page.getByLabel('每页资产数量').selectOption('25');
  await expect(rows).toHaveCount(25);
  await page.getByRole('button', { name: '下一页', exact: true }).click();
  await expect(page.getByText(/显示 26–50/)).toBeVisible();
  await page.getByLabel('每页资产数量').selectOption('100');
  await expect(rows).toHaveCount(69);
  await expect(page.getByRole('button', { name: '下一页', exact: true })).toBeDisabled();
  await page.getByLabel('每页资产数量').selectOption('10');
  await expect(rows).toHaveCount(10);

  // Partial selection state of the header checkbox.
  await rows.first().getByRole('checkbox').check();
  const selectAll = page.getByLabel('选择本页全部资产');
  expect(await selectAll.evaluate((element) => (element as HTMLInputElement).indeterminate)).toBe(
    true,
  );
  await selectAll.check();
  await expect(page.getByText('已选择 10 项')).toBeVisible();
  expect(await selectAll.evaluate((element) => (element as HTMLInputElement).indeterminate)).toBe(
    false,
  );

  // Blocking: batch reject asks for confirmation; dismissing changes nothing.
  page.once('dialog', (dialog) => void dialog.dismiss());
  await page.getByRole('button', { name: '批量驳回', exact: true }).click();
  await expect(page.getByText('已选择 10 项')).toBeVisible();
  expect(await rows.first().innerText()).not.toContain('rejected');

  // Passing: confirmed batch reject, then needs_review, then accept.
  page.once('dialog', (dialog) => void dialog.accept());
  await page.getByRole('button', { name: '批量驳回', exact: true }).click();
  await expect(rows.first()).toContainText('rejected');

  await selectAll.check();
  page.once('dialog', (dialog) => void dialog.accept());
  await page.getByRole('button', { name: '标记待复核', exact: true }).click();
  await expect(rows.first()).toContainText('needs_review');

  await selectAll.check();
  await page.getByRole('button', { name: '批量接受', exact: true }).click();
  // Blocking path: assets with unknown semantic fields may not be accepted in bulk.
  await expect(
    page.getByText(/assets with unknown semantic fields must remain needs_review or be rejected/),
  ).toBeVisible();
  await expect(rows.first()).toContainText('needs_review');

  // Passing path: a narrow, fully-known group accepts cleanly.
  await page.getByLabel('按用途筛选').selectOption('aead');
  await expect(page.getByText(/匹配 4 项/)).toBeVisible();
  await selectAll.check();
  await page.getByRole('button', { name: '批量接受', exact: true }).click();
  await expect(rows.first()).toContainText('accepted');
  await expect(page.getByText(/已选择 \d+ 项/)).toHaveCount(0);
  await page.getByLabel('按用途筛选').selectOption('');
  await expect(page.getByText(/匹配 69 项/)).toBeVisible();

  // Drawer: sections, focus trap, Escape restores the trigger.
  const detailTrigger = rows.first().getByRole('button', { name: '详情', exact: true });
  await detailTrigger.focus();
  await detailTrigger.click();
  const drawer = page.getByRole('dialog');
  await expect(drawer.getByRole('heading', { name: '结论', exact: true })).toBeVisible();
  await expect(drawer.getByRole('heading', { name: '证据', exact: true })).toBeVisible();
  await expect(drawer.getByRole('heading', { name: '上下文', exact: true })).toBeVisible();
  await expect(drawer.getByRole('heading', { name: '限制', exact: true })).toBeVisible();
  await expect(drawer.getByRole('heading', { name: 'PQC 迁移评估', exact: true })).toBeVisible();
  await expect(drawer.getByRole('heading', { name: '国密适配评估', exact: true })).toBeVisible();
  expect(await page.evaluate(() => Boolean(document.activeElement?.closest('.drawer')))).toBe(true);
  await shot(page, '03-assets-drawer');
  await page.keyboard.press('Escape');
  await expect(drawer).toBeHidden();
  await expect(detailTrigger).toBeFocused();

  // Reports are the current project's latest scan.
  const jsonPromise = page.waitForEvent('download');
  await page.getByRole('link', { name: '导出 JSON', exact: true }).click();
  const json = await jsonPromise;
  const jsonPath = await json.path();
  expect(jsonPath).not.toBeNull();
  const report = JSON.parse(await readFile(jsonPath!, 'utf8')) as {
    report_schema: string;
    asset_inventory: { items: unknown[] };
  };
  expect(report.report_schema).toBe('cryptaloom.report/v1');
  expect(report.asset_inventory.items).toHaveLength(69);

  const htmlPromise = page.waitForEvent('download');
  await page.getByRole('link', { name: '导出 HTML', exact: true }).click();
  const html = await htmlPromise;
  const htmlPath = await html.path();
  expect(htmlPath).not.toBeNull();
  expect(await readFile(htmlPath!, 'utf8')).toContain('资产清单');

  // Deep links: asset opens the drawer; algorithm preset filters the table.
  const project = await smokeProject(page);
  const firstAsset = await page.request.get(`/api/assets?project_id=${project.project_id}&limit=1`);
  const assetList = (await firstAsset.json()) as { items: Array<{ asset_id: string }> };
  const assetId = assetList.items[0]?.asset_id ?? '';
  await page.goto(`/#/assets?project=${encodeURIComponent(project.project_id)}&asset=${assetId}`);
  await page.reload();
  await expect(page.getByRole('dialog')).toBeVisible();
  await expect(
    page.getByRole('dialog').getByRole('heading', { name: '证据', exact: true }),
  ).toBeVisible();
  await page.keyboard.press('Escape');

  await page.goto(`/#/assets?project=${encodeURIComponent(project.project_id)}&algorithm=sm2`);
  await page.reload();
  await expect(page.getByLabel('按算法筛选')).toHaveValue('sm2');
  await expect(page.getByText(/匹配 4 项/)).toBeVisible();
  await shot(page, '03-assets');
});

test('04 PQC：七字段上下文、结论分布、分页、快照守卫与错误态', async ({ page }) => {
  await page.goto('/#/pqc');
  await expect(page.getByRole('heading', { name: 'PQC 迁移评估', exact: true })).toBeVisible();
  await selectSmoke(page, 'PQC 评估项目');
  await page.getByLabel('数据保密年限').fill('10');
  await page.getByLabel('迁移周期').fill('3');
  await page.getByLabel('部署协议').fill('TLS 1.3');
  await page.getByLabel('性能约束').fill('handshake-latency');
  await page.getByLabel('签名尺寸上限').fill('4096');
  await page.getByRole('button', { name: '运行评估' }).click();

  await expect(page.getByText('尚未开始', { exact: true })).toBeVisible();
  await expect(page.getByText('cryptaloom.pqc.migration', { exact: true })).toBeVisible();
  await expect(page.getByText(/不是迁移完成证明/)).toBeVisible();
  await expect(page.getByText(/结论分布/)).toBeVisible();
  await expect(page.getByText('migration_recommended', { exact: true }).first()).toBeVisible();
  await expect(page.getByText('needs_review', { exact: true }).first()).toBeVisible();
  await expect(
    page.getByText('no_unconditional_replacement', { exact: true }).first(),
  ).toBeVisible();
  await expect(page.getByText(/评估资产/).first()).toBeVisible();

  const table = page.locator('.table tbody tr').filter({ hasText: '迁移状态：not_started' });
  await expect(table.first()).toBeVisible();
  await shot(page, '04-pqc');

  // Blocking path: mixed snapshots are never silent. A new scan lands between
  // page 1 and page 2, so the digest changes.
  const project = await smokeProject(page);
  await startBackgroundScan(page, project.project_id);
  await page.getByRole('button', { name: '下一页', exact: true }).click();
  await expect(page.getByText(/翻页期间资产快照发生变化/)).toBeVisible();
  await page.getByRole('button', { name: '重新加载第一页', exact: true }).click();
  await expect(page.getByText(/翻页期间资产快照发生变化/)).toHaveCount(0);
  await shot(page, '04-pqc-snapshot-guard');

  // Passing path: a row opens the exact asset.
  await page.getByRole('link', { name: '查看资产' }).first().click();
  await expect(page.getByRole('heading', { name: '密码资产', exact: true })).toBeVisible();
  await expect(page.getByRole('dialog')).toBeVisible();
  await page.keyboard.press('Escape');

  // Blocking path: server failure is shown, not swallowed.
  await page.route('**/api/projects/*/assessments/pqc*', (route) =>
    route.fulfill({
      status: 500,
      contentType: 'application/json',
      body: JSON.stringify({ detail: 'pqc engine failed' }),
    }),
  );
  await page.goto('/#/pqc');
  await selectSmoke(page, 'PQC 评估项目');
  await page.getByRole('button', { name: '运行评估' }).click();
  await expect(page.getByText('pqc engine failed', { exact: true })).toBeVisible();
  await page.unroute('**/api/projects/*/assessments/pqc*');
});

test('05 国密：四字段上下文、SM 结论、22 条标准目录、三级/四级证据映射', async ({ page }) => {
  await page.goto('/#/guomi');
  await expect(page.getByRole('heading', { name: '国密适配评估', exact: true })).toBeVisible();
  await selectSmoke(page, 'Guomi 评估项目');
  await page.getByLabel('Guomi 部署协议').fill('TLCP 1.1');
  await page.getByLabel('目标运行时').selectOption('gmssl');
  await page.getByLabel('密钥管理约束').fill('hsm-required');
  await page.getByLabel('数据格式约束').fill('der-only');
  await page.getByRole('button', { name: '运行评估' }).click();

  await expect(page.getByText('cryptaloom.guomi.policy', { exact: true })).toBeVisible();
  await expect(page.getByText('guomi_candidate', { exact: true }).first()).toBeVisible();
  await expect(page.getByText('already_guomi', { exact: true }).first()).toBeVisible();
  await expect(page.getByText('否', { exact: true }).first()).toBeVisible();
  await expect(page.getByText(/不是国密合规认证/)).toBeVisible();
  await expect(page.getByText('sm4', { exact: true }).first()).toBeVisible();
  await shot(page, '05-guomi');

  // Standard catalog: 22 entries from the packaged catalog.
  await page.getByText(/查看 22 条标准目录/).click();
  await expect(page.getByText('GB/T 39786-2021').first()).toBeVisible();
  await expect(page.getByText('GB/T 32918.1-2016').first()).toBeVisible();

  // Control-item evidence mapping at level 3 and then level 4.
  await page.getByLabel('国密证据评估级别').selectOption('3');
  await page.getByRole('button', { name: '生成控制项证据映射' }).click();
  const evidenceCards = page.getByLabel('国密控制项证据摘要');
  await expect(evidenceCards).toBeVisible();
  await expect(page.getByText(/第 3 级/).first()).toBeVisible();
  await expect(evidenceCards.getByText('已观察到证据', { exact: true })).toBeVisible();
  await expect(evidenceCards.getByText('需人工复核', { exact: true })).toBeVisible();
  await expect(evidenceCards.getByText('无证据 / 不可评估', { exact: true })).toBeVisible();
  await shot(page, '05-guomi-evidence');
  await page.getByLabel('国密证据评估级别').selectOption('4');
  await page.getByRole('button', { name: '生成控制项证据映射' }).click();
  await expect(page.getByText(/第 4 级/).first()).toBeVisible();

  // Blocking path: switching project hides the previous project's report.
  await page.getByLabel('Guomi 评估项目').selectOption('');
  await expect(page.getByText(/选择项目与级别后生成映射/)).toBeVisible();

  // Blocking path: server failure surfaces.
  await page.route('**/api/projects/*/assessments/guomi*', (route) =>
    route.fulfill({
      status: 500,
      contentType: 'application/json',
      body: JSON.stringify({ detail: 'guomi engine failed' }),
    }),
  );
  await page.goto('/#/guomi');
  await selectSmoke(page, 'Guomi 评估项目');
  await page.getByRole('button', { name: '运行评估' }).click();
  await expect(page.getByText('guomi engine failed', { exact: true })).toBeVisible();
  await page.unroute('**/api/projects/*/assessments/guomi*');
});

test('06 迁移计划：双目标比较、474 个任务、决策与证据解除的阻断/通过', async ({ page }) => {
  await page.goto('/#/migration');
  await expect(page.getByRole('heading', { name: '双目标迁移计划', exact: true })).toBeVisible();
  await selectSmoke(page, '迁移计划项目');
  await page.getByLabel('双目标 profile').selectOption('pqc+guomi');
  await page.getByLabel('PQC 部署协议').fill('TLS 1.3');
  await page.getByLabel('PQC 数据保密年限').fill('10');
  await page.getByLabel('国密部署协议').fill('TLCP 1.1');
  await page.getByLabel('国密目标运行时').selectOption('gmssl');
  await page.getByRole('button', { name: '运行双目标比较' }).click();

  await expect(page.getByLabel('双目标评估摘要')).toBeVisible();
  await expect(page.getByText('PQC 规则包', { exact: true })).toBeVisible();
  await expect(page.getByText('国密规则包', { exact: true })).toBeVisible();
  await expect(page.getByText(/合规声明：否/)).toBeVisible();
  await expect(page.getByText(/不合并 verdict/)).toBeVisible();

  await page.getByRole('button', { name: '生成迁移计划' }).click();
  const planSummary = page.getByLabel('迁移计划摘要');
  await expect(planSummary).toBeVisible();
  await expect(planSummary).toContainText('474');
  await expect(planSummary).toContainText('证据不足阻塞');
  await expect(page.getByRole('link', { name: 'JSON 报告' })).toBeVisible();
  const jsonPromise = page.waitForEvent('download');
  await page.getByRole('link', { name: 'JSON 报告' }).click();
  const report = await jsonPromise;
  expect(report.suggestedFilename()).toMatch(/cryptaloom-.*-plan-v1\.json$/);
  await shot(page, '06-migration');

  // Passing path: a human decision on the first task.
  await page.getByRole('button', { name: '决策 / 证据' }).first().click();
  await expect(page.getByRole('heading', { name: /任务决策与证据/ })).toBeVisible();
  // Blocking path: short reason and empty owner never reach the server.
  await page.getByLabel('决策负责人').fill('');
  await page.getByLabel('决策理由').fill('ab');
  await page.getByRole('button', { name: '保存决策' }).click();
  await expect(page.getByText('理由至少 3 个字符')).toBeVisible();
  await page.getByLabel('决策负责人').fill('alice-e2e');
  await page.getByLabel('决策理由').fill('ab');
  await page.getByRole('button', { name: '保存决策' }).click();
  await expect(page.getByText('理由至少 3 个字符')).toBeVisible();

  // Blocking path (server side): accepted cannot be not_applicable → 422.
  const planPage = await page.request.get(
    `/api/projects/${(await smokeProject(page)).project_id}/migration-plans/1?limit=1&offset=0`,
  );
  expect(planPage.ok()).toBeTruthy();
  const planBody = (await planPage.json()) as { task_states: Array<{ task_id: string }> };
  const taskId = planBody.task_states[0]?.task_id ?? '';
  expect(taskId).toBeTruthy();
  const guard = await page.request.put(
    `/api/projects/${(await smokeProject(page)).project_id}/migration-plans/1/tasks/${taskId}/decision`,
    {
      data: {
        decision: 'accepted',
        reason: '拒绝原因说明',
        owner: 'smoke',
        status: 'not_applicable',
      },
    },
  );
  expect(guard.status()).toBe(422);
  expect(JSON.stringify(await guard.json())).toContain('not_applicable');
  const emptyReason = await page.request.put(
    `/api/projects/${(await smokeProject(page)).project_id}/migration-plans/1/tasks/${taskId}/decision`,
    { data: { decision: 'accepted', reason: '  ', owner: 'smoke', status: 'not_started' } },
  );
  expect([400, 422]).toContain(emptyReason.status());

  // Passing path: valid decision is recorded and reflected in the table.
  await page.getByLabel('决策负责人').fill('alice-e2e');
  await page.getByLabel('决策理由').fill('确认候选评审路径');
  await page.getByRole('button', { name: '保存决策' }).click();
  await expect(page.getByText(/已记录：accepted/)).toBeVisible();
  await expect(page.getByText(/alice-e2e：确认候选评审路径/).first()).toBeVisible();
  await shot(page, '06-migration-decision');

  // Blocking path: manual evidence release requires ≥10 characters.
  const closeButtons = page.getByRole('button', { name: '解除此证据' });
  if ((await closeButtons.count()) > 0) {
    await closeButtons.first().click();
    await page.getByLabel('人工声明').fill('太短');
    await page.getByLabel('证据解除人').fill('alice-e2e');
    await page.getByRole('button', { name: '提交解除' }).click();
    await expect(page.getByText(/人工声明至少 10 个字符/)).toBeVisible();

    // Passing path: a real declaration closes the blocker, undo reopens it.
    await page.getByLabel('人工声明').fill('依据架构评审记录，已核对传输协议与密钥管理范围');
    await page.getByRole('button', { name: '提交解除' }).click();
    await expect(page.getByText(/已解除「/)).toBeVisible();
    await expect(page.getByText('已解除 1', { exact: true })).toBeVisible();
    await page.getByRole('button', { name: '撤销解除' }).first().click();
    await expect(page.getByText(/已撤销解除，该证据重新计为未解除/)).toBeVisible();
  } else {
    test.info().annotations.push({
      type: 'note',
      description: '该任务没有未解除的证据阻塞，解除/撤销路径由其他任务在 API 测试覆盖',
    });
  }

  // Blocking path: batch write needs the overwrite confirmation.
  await page.getByRole('button', { name: '批量决策', exact: true }).click();
  const batchWrite = page.getByRole('button', { name: /批量写入 \d+ 条/ });
  await expect(batchWrite).toBeDisabled();
  await page.getByLabel('批量决策负责人').fill('batch-e2e');
  await page.getByLabel('批量决策理由').fill('批量冒烟决策');
  await page.getByText('确认覆盖这些任务已有的决策').click();
  await expect(batchWrite).toBeEnabled();
  await batchWrite.click();
  await expect(page.getByText(/已批量记录 \d+ 条/)).toBeVisible();
  await shot(page, '06-migration-batch');
});

test('07 迁移验证：计划、工具能力、运行证据、跨扫描比较', async ({ page }) => {
  await page.goto('/#/validation');
  await expect(page.getByRole('heading', { name: '迁移验证', exact: true })).toBeVisible();
  await expect(page.getByText(/外部工具缺失会降级为 not_applicable/)).toBeVisible();

  // This page reads a saved plan; create it when the suite runs in isolation.
  const project = await smokeProject(page);
  const existing = await page.request.get(
    `/api/projects/${project.project_id}/migration-plans/1?limit=1&offset=0`,
  );
  if (!existing.ok()) {
    const created = await page.request.post(`/api/projects/${project.project_id}/migration-plans`, {
      data: {
        profile: 'pqc+guomi',
        plan_version: 1,
        pqc_context: { data_confidentiality_years: 10, migration_duration_years: 3 },
        guomi_context: { deployment_protocol: 'TLCP 1.1', target_runtime: 'gmssl' },
      },
    });
    expect(created.ok()).toBeTruthy();
    await page.reload();
  }

  await selectSmoke(page, '验证项目');
  await page.getByRole('button', { name: '加载验证计划' }).click();

  await expect(page.getByText('OpenSSL', { exact: true })).toBeVisible();
  await expect(page.getByText('GmSSL', { exact: true })).toBeVisible();
  await expect(page.getByText(/缺失工具不会伪造测试结果/)).toBeVisible();
  await expect(page.getByRole('button', { name: '刷新工具探测' })).toBeVisible();
  await expect(page.getByText(/共 \d+ 个；状态来自持久化运行记录/)).toBeVisible();
  await expect(page.getByLabel('验证计划摘要')).toContainText('验证任务');
  await expect(page.getByText(/测试通过只更新证据状态，不把迁移任务直接标成完成/)).toBeVisible();
  await shot(page, '07-validation');

  // Blocking path: a task without an applicable template cannot be run.
  await page.getByLabel('筛选测试状态').selectOption('not_applicable');
  await expect(page.getByText(/没有适用模板|无适用模板/).first()).toBeVisible();
  await page.getByRole('button', { name: '清除筛选', exact: true }).click();

  // Passing path: run a real signature test through OpenSSL.
  await page.getByLabel('筛选测试状态').selectOption('not_started');
  await expect(page.getByText(/当前筛选\d+ 个/)).toBeVisible();
  await page.getByRole('button', { name: '选择 / 查看' }).first().click();
  await expect(page.getByRole('heading', { name: '运行验证', exact: true })).toBeVisible();
  await page.getByLabel('验证适配器').selectOption('openssl');
  await page.getByRole('button', { name: '运行并保存证据' }).click();
  await expect(page.getByRole('heading', { name: '最近一次运行' })).toBeVisible();
  const runEvidence = page.getByLabel('验证运行证据');
  await expect(runEvidence).toContainText('测试通过');
  await expect(runEvidence).toContainText('部分证据');
  await expect(runEvidence).toContainText(/\d+\/\d+/);
  await expect(runEvidence).toContainText('退出码与日志摘要已保存');
  await expect(runEvidence).toContainText('未提供');
  await expect(runEvidence).toContainText('<tmp>');
  await expect(runEvidence).toContainText('单次测试通过不等于全系统安全');
  await expect(page.getByLabel('验证计划摘要')).toContainText('测试通过 1');
  await shot(page, '07-validation-run');

  // Passing path: cross-scan comparison between the two earliest scans.
  const before = page.getByLabel('比较的 before 扫描');
  const after = page.getByLabel('比较的 after 扫描');
  await before.selectOption({ index: 1 });
  await after.selectOption({ index: 2 });
  await page.getByRole('button', { name: '比较资产差异' }).click();
  await expect(page.getByText(/覆盖完整/)).toBeVisible();
  await expect(page.getByText('未覆盖：无')).toBeVisible();
  await expect(page.getByText(/migrated 表示同一路径观察到计划目标算法/)).toBeVisible();
  await shot(page, '07-validation-compare');

  // Blocking path: identical before/after is rejected instead of faked.
  await before.selectOption({ index: 1 });
  await after.selectOption({ index: 1 });
  await page.getByRole('button', { name: '比较资产差异' }).click();
  await expect(page.getByText(/不能是同一扫描/)).toBeVisible();
});

test('08 关系图：过滤、节点计数、邻域展开、边证据与资产深链', async ({ page }) => {
  await page.goto('/#/graph');
  await expect(page.getByRole('heading', { name: '依赖关系图', exact: true })).toBeVisible();
  await selectSmoke(page, '图项目');
  await expect(page.getByText(/节点/).first()).toBeVisible();
  await expect(page.getByText(/151/).first()).toBeVisible();
  await expect(page.getByText(/332/).first()).toBeVisible();

  await page.getByLabel('按节点类型过滤').selectOption('algorithm');
  await expect(page.locator('.graph-node').first()).toBeVisible();
  await page.locator('.graph-node').first().click();
  await expect(page.getByRole('button', { name: '返回全图', exact: true })).toBeVisible();
  await expect(page.getByText('局部邻域：2 层', { exact: true })).toBeVisible();
  await expect(page.getByRole('heading', { name: '当前节点', exact: true })).toBeVisible();
  await expect(page.getByRole('heading', { name: '边与证据', exact: true })).toBeVisible();
  await expect(page.getByRole('link', { name: '在资产清单中查看', exact: true })).toBeVisible();
  await shot(page, '08-graph-focus');

  await page.getByRole('button', { name: '返回全图', exact: true }).click();
  await page.getByLabel('按关系过滤').selectOption('calls_api');
  await expect(page.locator('.graph-node').first()).toBeVisible();
  await page.getByLabel('按关系过滤').selectOption('');

  // Blocking path: protocol nodes need runtime evidence and stay empty.
  await page.getByLabel('按节点类型过滤').selectOption('protocol');
  await expect(page.getByText(/当前过滤条件下没有节点/)).toBeVisible();
  await page.getByLabel('按节点类型过滤').selectOption('asset');

  // Asset node deep link opens the exact asset drawer.
  const assetNode = page.locator('.graph-node--asset').first();
  await expect(assetNode).toBeVisible();
  await assetNode.click();
  await page
    .getByRole('link', { name: /打开资产/ })
    .first()
    .click();
  await expect(page.getByRole('heading', { name: '密码资产', exact: true })).toBeVisible();
  await expect(page.getByRole('dialog')).toBeVisible();
  await page.keyboard.press('Escape');
  await shot(page, '08-graph');
});

test('09 规则：统计、规则包表、详情搜索/语言筛选、一致性校验与失败态', async ({ page }) => {
  await page.goto('/#/rules');
  await expect(page.getByRole('heading', { name: '规则', exact: true })).toBeVisible();
  await expect(page.getByRole('button', { name: '运行一致性校验' })).toBeVisible();
  await expect(page.getByLabel('规则统计')).toBeVisible();
  await expect(page.getByText(/个已加载规则包/)).toBeVisible();
  await expect(page.getByText('crypto.api.python.cryptography', { exact: true })).toBeVisible();
  await expect(page.getByText('crypto.api.java.jca', { exact: true })).toBeVisible();

  await page.getByLabel('搜索规则').fill('SM2');
  await expect(page.locator('tbody tr').filter({ hasText: /sm2/i }).first()).toBeVisible();
  await page.getByLabel('筛选规则语言').selectOption('python');
  await expect(
    page
      .locator('tbody tr')
      .filter({ hasText: /python/i })
      .first(),
  ).toBeVisible();
  await page.getByLabel('搜索规则').fill('no-such-rule');
  await expect(page.getByText(/没有符合筛选条件的规则/)).toBeVisible();
  await page.getByLabel('搜索规则').fill('');
  await page.getByLabel('筛选规则语言').selectOption('');

  // Passing path: runtime consistency check.
  await page.getByRole('button', { name: '运行一致性校验' }).click();
  await expect(page.getByText('一致性校验通过')).toBeVisible();
  await expect(page.getByText('没有未解析的算法或库引用。')).toBeVisible();
  const validateRegion = page.getByLabel('一致性校验通过');
  await expect(validateRegion).toBeVisible();
  await expect(validateRegion).toContainText('443');
  await expect(validateRegion).toContainText(/检查/);
  await shot(page, '09-rules');

  // Blocking path: validation failure is reported, not faked as success.
  await page.route('**/api/rules/validate', (route) =>
    route.fulfill({
      status: 500,
      contentType: 'application/json',
      body: JSON.stringify({ detail: 'rule pack exploded' }),
    }),
  );
  await page.getByRole('button', { name: '运行一致性校验' }).click();
  await expect(page.getByText('rule pack exploded', { exact: true })).toBeVisible();
  await page.unroute('**/api/rules/validate');
});

test('10 扫描记录：覆盖统计、条目/命中分页、四类报告、最新扫描删除阻断', async ({ page }) => {
  await page.goto('/#/scans');
  await expect(page.getByRole('heading', { name: '扫描记录', exact: true })).toBeVisible();
  // The exact history length depends on how many scans earlier cases triggered.
  const scanPage = (await (await page.request.get('/api/scans/page?limit=1&offset=0')).json()) as {
    total: number;
  };
  const scanTotal = scanPage.total;
  expect(scanTotal).toBeGreaterThanOrEqual(2);
  await expect(page.getByText(`扫描历史共 ${scanTotal} 条`)).toBeVisible();
  const rows = page.locator('table tbody tr');
  await expect(rows).toHaveCount(scanTotal);

  await rows.first().getByRole('button', { name: '详情', exact: true }).click();
  await expect(page.getByRole('heading', { name: /扫描详情/ })).toBeVisible();
  await expect(page.getByText('统一覆盖统计')).toBeVisible();
  await expect(page.locator('tr').filter({ hasText: 'eligible（发现源文件' })).toContainText('8');
  await expect(page.locator('tr').filter({ hasText: 'parsed（解析成功）' })).toContainText('8');
  await expect(page.locator('tr').filter({ hasText: 'confirmed（确认）' })).toContainText('68');
  await expect(page.locator('tr').filter({ hasText: 'candidate（候选）' })).toContainText('1');
  await expect(page.locator('tr').filter({ hasText: 'unknown（用途未知）' })).toContainText('17');
  await expect(page.getByText(/本页 8 条/)).toBeVisible();
  await expect(page.getByText(/本页 50 \/ 筛选后 69 条/)).toBeVisible();

  // Findings pagination: 50 then 19.
  await page.getByLabel('扫描命中分页').getByRole('button', { name: '下一页' }).click();
  await expect(page.getByText(/本页 19 \/ 筛选后 69 条/)).toBeVisible();
  await shot(page, '10-scans-detail');

  const jsonPromise = page.waitForEvent('download');
  await page.getByRole('link', { name: 'JSON 报告', exact: true }).click();
  expect((await jsonPromise).suggestedFilename()).toMatch(/\.json$/);

  const htmlPromise = page.waitForEvent('download');
  await page.getByRole('link', { name: 'HTML 报告', exact: true }).click();
  const html = await htmlPromise;
  const htmlPath = await html.path();
  expect(htmlPath).not.toBeNull();
  expect(await readFile(htmlPath!, 'utf8')).toContain('资产清单');

  const sarifPromise = page.waitForEvent('download');
  await page.getByRole('link', { name: 'SARIF 报告', exact: true }).click();
  const sarif = await sarifPromise;
  const sarifPath = await sarif.path();
  expect(sarifPath).not.toBeNull();
  const sarifJson = JSON.parse(await readFile(sarifPath!, 'utf8')) as { version: string };
  expect(sarifJson.version).toBe('2.1.0');

  await page.getByRole('button', { name: 'CBOM 导出' }).click();
  await expect(page.getByRole('heading', { name: /CBOM 导出/ })).toBeVisible();
  await expect(page.getByText(/CycloneDX 1\.7/)).toBeVisible();
  await expect(page.getByText(/69 个资产/)).toBeVisible();
  await expect(page.getByText(/完整（completed 且未截断）/)).toBeVisible();
  const cbomPromise = page.waitForEvent('download');
  await page.getByRole('link', { name: '下载 CBOM 文件' }).click();
  expect((await cbomPromise).suggestedFilename()).toMatch(/\.json$/);
  await page.getByRole('button', { name: '关闭', exact: true }).click();

  // Blocking path: the latest completed scan keeps its asset baseline.
  const latestDelete = rows.first().getByRole('button', { name: '删除', exact: true });
  await expect(latestDelete).toBeDisabled();
  await expect(rows.first()).toContainText('最新一次产生资产基线的扫描');

  // Passing path: an older scan can be deleted after confirmation.
  const olderRow = rows.nth(1);
  await expect(olderRow.getByRole('button', { name: '删除', exact: true })).toBeEnabled();
  page.once('dialog', (dialog) => void dialog.dismiss());
  await olderRow.getByRole('button', { name: '删除', exact: true }).click();
  await expect(page.getByText(`扫描历史共 ${scanTotal} 条`)).toBeVisible();
  page.once('dialog', (dialog) => void dialog.accept());
  await olderRow.getByRole('button', { name: '删除', exact: true }).click();
  await expect(page.getByText('扫描记录已删除。')).toBeVisible();
  await expect(page.getByText(`扫描历史共 ${scanTotal - 1} 条`)).toBeVisible();
  await shot(page, '10-scans');
});

test('11 设置：主题、默认配置校验、备份下载/恢复、清理与服务的阻断确认', async ({ page }) => {
  await page.goto('/#/settings');
  await expect(page.getByRole('heading', { name: '设置', exact: true })).toBeVisible();
  await expect(page.getByText('服务版本', { exact: true })).toBeVisible();
  await expect(page.getByText('数据目录', { exact: true })).toBeVisible();
  await expect(page.getByText('schema 版本', { exact: true })).toBeVisible();
  await expect(page.getByRole('button', { name: '关闭本地服务', exact: true })).toBeVisible();

  // Theme: toggled in the topbar and persisted in localStorage.
  await page.getByLabel('切换到深色主题').click();
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark');
  expect(await page.evaluate(() => localStorage.getItem('cryptaloom.theme'))).toBe('dark');
  await page.getByLabel('切换到浅色主题').click();
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'light');

  // Blocking path: invalid default scan config is rejected with the server reason.
  await page.getByLabel('最大目录深度').fill('32');
  await page.getByRole('button', { name: '保存配置', exact: true }).click();
  await expect(page.getByText(/已保存。新添加的项目会使用这份默认配置/)).toBeVisible();
  const badConfig = await page.request.put('/api/settings', {
    data: {
      key: 'default_scan_config',
      value: {
        excluded_dirs: [],
        enabled_languages: [],
        analyzers: {},
        max_file_size_bytes: 2097152,
        max_depth: 0,
        workers: 0,
        follow_symlinks: false,
        respect_gitignore: true,
      },
    },
  });
  expect(badConfig.status()).toBe(400);
  expect(JSON.stringify(await badConfig.json())).toContain('max_depth');

  // Passing path: consistent SQLite backup.
  const backupPromise = page.waitForEvent('download');
  await page.getByRole('button', { name: '下载数据备份', exact: true }).click();
  const backup = await backupPromise;
  expect(backup.suggestedFilename()).toMatch(/cryptaloom-backup-.*\.sqlite3/);
  const backupPath = await backup.path();
  expect(backupPath).not.toBeNull();
  if (backupPath) {
    const raw = await readFile(backupPath);
    expect(raw.subarray(0, 15).toString('utf8')).toBe('SQLite format 3');
  }

  // Blocking path: a non-SQLite file is rejected and the snapshot path is disclosed.
  page.once('dialog', (dialog) => void dialog.accept());
  await page.getByLabel('选择备份文件').setInputFiles({
    name: 'not-a-backup.txt',
    mimeType: 'text/plain',
    buffer: Buffer.from('this is not sqlite'),
  });
  const restoreError = page.getByRole('alert');
  await expect(restoreError).toContainText('restore failed: backup cannot be opened');
  await expect(restoreError).toContainText('pre-restore');

  // Passing path: restoring the snapshot just downloaded.
  if (backupPath) {
    page.once('dialog', (dialog) => void dialog.accept());
    await page.getByLabel('选择备份文件').setInputFiles(backupPath);
    await expect(page.getByText(/schema v\d+/)).toBeVisible();
  }

  // Blocking paths: clear-data without confirmation, both in the client and API.
  const projectsBefore = (await (await page.request.get('/api/projects')).json()) as unknown[];
  page.once('dialog', (dialog) => void dialog.dismiss());
  await page.getByRole('button', { name: '清理全部数据', exact: true }).click();
  expect(((await (await page.request.get('/api/projects')).json()) as unknown[]).length).toBe(
    projectsBefore.length,
  );
  const unconfirmed = await page.request.post('/api/admin/clear-data', { data: {} });
  expect(unconfirmed.status()).toBe(400);
  expect(JSON.stringify(await unconfirmed.json())).toContain('confirm');

  // Shutdown also requires confirmation; dismissing must leave the service up.
  page.once('dialog', (dialog) => void dialog.dismiss());
  await page.getByRole('button', { name: '关闭本地服务', exact: true }).click();
  const health = await page.request.get('/api/health');
  expect(health.ok()).toBeTruthy();
  await shot(page, '11-settings');
});

test('12 全局外壳：健康探测、主题、未知路由回退与离线态', async ({ page }) => {
  await page.goto('/#/dashboard');
  await expect(page.getByText('本地服务在线')).toBeVisible();
  await expect(page.getByLabel('全局项目')).toBeVisible();

  // Blocking path: an unknown hash route falls back to the dashboard.
  await page.goto('/#/not-a-real-page');
  await expect(page.getByRole('heading', { name: '总览', exact: true })).toBeVisible();

  // Blocking path: offline detection is shown, then recovers.
  await page.route('**/api/health', (route) =>
    route.fulfill({ status: 500, contentType: 'application/json', body: '{}' }),
  );
  await page.goto('/#/dashboard');
  await expect(page.getByText('本地服务离线')).toBeVisible({ timeout: 30_000 });
  await page.unroute('**/api/health');
  await page.getByRole('button', { name: '刷新', exact: true }).click();
  await expect(page.getByText('本地服务在线')).toBeVisible({ timeout: 30_000 });
  await shot(page, '12-shell');
});
