import { expect, test } from '@playwright/test';
import { readFile } from 'node:fs/promises';

test('PQC assessment stays usage-driven and never claims migration completion', async ({
  page,
}) => {
  await page.goto('/#/pqc');
  await expect(page.getByRole('heading', { name: 'PQC 迁移评估', exact: true })).toBeVisible();
  await page.getByLabel('PQC 评估项目').selectOption({ label: '[FIXTURE] v05-playwright' });
  await page.getByLabel('数据保密年限').fill('10');
  await page.getByLabel('迁移周期').fill('3');
  await page.getByLabel('部署协议').fill('TLS 1.3');
  await page.getByRole('button', { name: '运行评估' }).click();

  await expect(page.getByText('尚未开始', { exact: true })).toBeVisible();
  await expect(page.getByText('cryptaloom.pqc.migration', { exact: true })).toBeVisible();
  await expect(page.getByText('no_unconditional_replacement').first()).toBeVisible();
  await expect(page.getByText('not_primary_pqc_target').first()).toBeVisible();
  await expect(page.getByText('无 PQC 替换候选').first()).toBeVisible();
  await expect(page.getByText(/不是迁移完成证明/)).toBeVisible();

  await page.getByRole('link', { name: '查看资产' }).first().click();
  const drawer = page.getByRole('dialog');
  await expect(drawer.getByRole('heading', { name: 'PQC 迁移评估', exact: true })).toBeVisible();
  await expect(drawer.getByText(/当前已被攻破的断言：false/)).toBeVisible();
  await expect(drawer.getByRole('heading', { name: '国密适配评估', exact: true })).toBeVisible();
  await expect(drawer.getByText(/guomi_candidate/).first()).toBeVisible();
});

test('Guomi assessment keeps SM2/SM3/SM4 contexts separate and never claims compliance', async ({
  page,
}) => {
  await page.goto('/#/guomi');
  await expect(page.getByRole('heading', { name: '国密适配评估', exact: true })).toBeVisible();
  await page.getByLabel('Guomi 评估项目').selectOption({ label: '[FIXTURE] v05-playwright' });
  await page.getByLabel('Guomi 部署协议').fill('TLCP 1.1');
  await page.getByLabel('目标运行时').selectOption('gmssl');
  await page.getByRole('button', { name: '运行评估' }).click();

  await expect(page.getByText('cryptaloom.guomi.policy', { exact: true })).toBeVisible();
  await expect(page.getByText('否', { exact: true })).toBeVisible();
  await expect(page.getByText('guomi_candidate').first()).toBeVisible();
  await expect(page.getByText('sm3').first()).toBeVisible();
  await expect(page.getByText('guomi.hash.legacy').first()).toBeVisible();
  await expect(page.getByText(/不是国密合规认证/)).toBeVisible();

  await page.getByRole('link', { name: '查看资产' }).first().click();
  const drawer = page.getByRole('dialog');
  await expect(drawer.getByRole('heading', { name: '国密适配评估', exact: true })).toBeVisible();
  await expect(drawer.getByText(/compliance_claimed/)).toBeVisible();
  await expect(drawer.getByText(/接口/).first()).toBeVisible();
});

test('dual-target migration plan keeps both verdicts and records a human decision', async ({
  page,
}) => {
  await page.goto('/#/migration');
  await expect(page.getByRole('heading', { name: '双目标迁移计划', exact: true })).toBeVisible();
  await expect(page.getByText(/不合并 verdict/)).toBeVisible();
  await page.getByLabel('迁移计划项目').selectOption({ label: '[FIXTURE] v05-playwright' });
  await page.getByLabel('PQC 部署协议').fill('TLS 1.3');
  await page.getByLabel('PQC 数据保密年限').fill('10');
  await page.getByLabel('国密部署协议').fill('TLCP 1.1');
  await page.getByLabel('国密目标运行时').selectOption('gmssl');
  await page.getByRole('button', { name: '运行双目标比较' }).click();

  await expect(page.getByLabel('双目标评估摘要')).toBeVisible();
  await expect(page.getByText('PQC 规则包', { exact: true })).toBeVisible();
  await expect(page.getByText('国密规则包', { exact: true })).toBeVisible();
  await expect(page.getByText(/合规声明：否/)).toBeVisible();
  await expect(page.getByText(/混合方案/).first()).toBeVisible();

  await page.getByRole('button', { name: '生成迁移计划' }).click();
  await expect(page.getByLabel('迁移计划摘要')).toBeVisible();
  await expect(page.getByText(/本页只记录计划与人工决定/)).toBeVisible();
  await expect(page.getByRole('link', { name: 'JSON 报告' })).toBeVisible();

  await page.getByRole('button', { name: '决策 / 证据' }).first().click();
  await page.getByLabel('决策负责人').fill('alice-e2e');
  await page.getByLabel('决策理由').fill('确认候选评审路径');
  await page.getByRole('button', { name: '保存决策' }).click();
  await expect(page.getByText(/已记录：accepted/)).toBeVisible();
  await expect(page.getByText(/alice-e2e：确认候选评审路径/)).toBeVisible();
});

test('validation page discloses tools, tasks, scope and evidence boundaries', async ({ page }) => {
  await page.goto('/#/validation');
  await expect(page.getByRole('heading', { name: '迁移验证证据', exact: true })).toBeVisible();
  await expect(page.getByText(/外部工具缺失会降级为 not_applicable/)).toBeVisible();

  const projectsResponse = await page.request.get('/api/projects');
  expect(projectsResponse.ok()).toBeTruthy();
  const projects = (await projectsResponse.json()) as Array<{
    project_id: string;
    name: string;
  }>;
  const fixture = projects.find((project) => project.name === '[FIXTURE] v05-playwright');
  expect(fixture).toBeTruthy();
  if (!fixture) throw new Error('fixture project is missing');

  const created = await page.request.post(`/api/projects/${fixture.project_id}/migration-plans`, {
    data: { profile: 'pqc+guomi', plan_version: 1 },
  });
  expect([200, 409]).toContain(created.status());

  await page.getByLabel('验证项目').selectOption({ label: '[FIXTURE] v05-playwright' });
  await page.getByRole('button', { name: '加载验证计划' }).click();

  await expect(page.getByText('工具能力', { exact: true })).toBeVisible();
  await expect(page.getByText('验证计划范围', { exact: true })).toBeVisible();
  await expect(page.getByRole('heading', { name: '验证任务', exact: true })).toBeVisible();
  await expect(page.getByRole('link', { name: 'JSON 验证报告' })).toBeVisible();
  await expect(page.getByText('OpenSSL', { exact: true })).toBeVisible();
  await expect(page.getByText(/验证只覆盖记录的工具版本、环境和明确列出的用例/)).toBeVisible();
  await expect(page.getByText(/测试通过只更新证据状态，不把迁移任务直接标成完成/)).toBeVisible();
});

test('real inventory, graph, reports and review refresh', async ({ page }) => {
  await page.goto('/#/assets');
  await expect(page.getByRole('heading', { name: '密码资产', exact: true })).toBeVisible();
  await page.getByLabel('资产项目').selectOption({ label: '[FIXTURE] v05-playwright' });
  await expect(page.getByText(/是测试 fixture/)).toBeVisible();

  const rows = page.locator('.asset-table tbody tr');
  await expect(rows).toHaveCount(10);
  await expect(page.getByText(/匹配 25 项/)).toBeVisible();

  await page.getByLabel('搜索资产').fill('asset-that-does-not-exist');
  await page.getByRole('button', { name: '查询', exact: true }).click();
  await expect(page.getByText(/没有匹配的资产/)).toBeVisible();
  await page.getByLabel('搜索资产').fill('sha256');
  await page.getByRole('button', { name: '查询', exact: true }).click();
  await expect(rows).toHaveCount(10);

  await page.getByLabel('按操作筛选').selectOption('hash');
  await expect(rows).toHaveCount(10);
  await page.getByLabel('按算法筛选').selectOption('sha256');
  await expect(page.getByText(/匹配 25 项/)).toBeVisible();

  await page.getByRole('button', { name: '下一页', exact: true }).click();
  await expect(rows).toHaveCount(10);
  await expect(page.getByText(/显示 11–20/)).toBeVisible();
  await page.getByRole('button', { name: '下一页', exact: true }).click();
  await expect(rows).toHaveCount(5);
  await expect(page.getByText(/显示 21–25/)).toBeVisible();
  await page.getByRole('button', { name: '上一页', exact: true }).click();
  await expect(rows).toHaveCount(10);

  await rows.first().getByRole('button', { name: '详情', exact: true }).click();
  const drawer = page.getByRole('dialog');
  await expect(drawer).toBeVisible();
  await expect(drawer.getByRole('heading', { name: '结论', exact: true })).toBeVisible();
  await expect(drawer.getByRole('heading', { name: '证据', exact: true })).toBeVisible();
  await expect(drawer.getByText(/not_evaluated/)).toHaveCount(0);
  await expect(drawer.getByText(/静态分析/).first()).toBeVisible();
  await drawer.getByRole('button', { name: '关闭', exact: true }).click();

  await rows.first().getByRole('checkbox').check();
  await page.getByRole('button', { name: '批量接受', exact: true }).click();
  await expect(rows.first()).toContainText('accepted');
  await expect(page.getByText(/已选择 1 项/)).toHaveCount(0);

  const jsonDownloadPromise = page.waitForEvent('download');
  await page.getByRole('link', { name: '导出 JSON', exact: true }).click();
  const jsonDownload = await jsonDownloadPromise;
  expect(jsonDownload.suggestedFilename()).toMatch(/\.json$/);
  const jsonPath = await jsonDownload.path();
  expect(jsonPath).not.toBeNull();
  const report = JSON.parse(await readFile(jsonPath!, 'utf8')) as {
    report_schema: string;
    asset_inventory: { items: Array<{ asset_id: string; review_status: string }> };
  };
  expect(report.report_schema).toBe('cryptaloom.report/v1');
  expect(report.asset_inventory.items).toHaveLength(25);
  expect(
    report.asset_inventory.items.filter((asset) => asset.review_status === 'accepted'),
  ).toHaveLength(1);

  const htmlDownloadPromise = page.waitForEvent('download');
  await page.getByRole('link', { name: '导出 HTML', exact: true }).click();
  const htmlDownload = await htmlDownloadPromise;
  expect(htmlDownload.suggestedFilename()).toMatch(/\.html$/);
  const htmlPath = await htmlDownload.path();
  const html = await readFile(htmlPath!, 'utf8');
  expect(html).toContain('资产清单');
  expect(html).toContain('PQC 迁移评估');
  expect(html).toContain('Guomi 工程评估');
  expect(html).toContain('合规声明：False');
  expect(html).not.toContain('<script');

  await page.getByRole('button', { name: '关系图', exact: true }).click();
  await expect(page.getByRole('heading', { name: '依赖关系图', exact: true })).toBeVisible();
  await page.getByLabel('按节点类型过滤').selectOption('algorithm');
  await expect(page.locator('.graph-node').first()).toBeVisible();
  await page.locator('.graph-node').first().click();
  await expect(page.getByRole('button', { name: '返回全图', exact: true })).toBeVisible();
  await expect(page.getByText('局部邻域：2 层', { exact: true })).toBeVisible();
  await page.getByRole('link', { name: '在资产清单中查看', exact: true }).click();
  await expect(page.getByRole('heading', { name: '密码资产', exact: true })).toBeVisible();
  await expect(page.getByLabel('按算法筛选')).toHaveValue('sha256');
  await expect(page.getByText(/匹配 25 项/)).toBeVisible();

  await page.getByRole('button', { name: '关系图', exact: true }).click();
  await page.getByLabel('按节点类型过滤').selectOption('protocol');
  await expect(page.getByText(/当前过滤条件下没有节点/)).toBeVisible();

  await page.getByRole('button', { name: '总览', exact: true }).click();
  await expect(
    page.getByText('当前资产（最新检测扫描）', { selector: '.stat__label' }),
  ).toBeVisible();
  await expect(page.locator('.stat').filter({ hasText: '当前资产（最新检测扫描）' })).toContainText(
    '25',
  );
  await page.getByRole('button', { name: '刷新', exact: true }).click();
  await expect(page.locator('.stat').filter({ hasText: '当前资产（最新检测扫描）' })).toContainText(
    '25',
  );
});

test('scan detail exposes the persisted symbol and call statistics', async ({ page }) => {
  await page.goto('/#/scans');
  await expect(page.getByRole('heading', { name: '扫描记录', exact: true })).toBeVisible();
  await page.locator('tbody tr').first().getByRole('button', { name: '详情', exact: true }).click();
  await expect(page.getByRole('heading', { name: '统一覆盖统计' })).toBeVisible();
  await expect(page.getByText('符号、调用与传播统计')).toBeVisible();

  const symbolsRow = page.getByRole('row', { name: /符号总数/ });
  await expect(symbolsRow).toContainText('27');
  const callsRow = page.getByRole('row', { name: /调用点总数/ });
  await expect(callsRow).not.toContainText('—');
  const graphEdgesRow = page.getByRole('row', { name: /调用图边/ });
  await expect(graphEdgesRow).toContainText('2');
});

test('function detail exposes signature, limits and asset-bearing call impact', async ({ page }) => {
  await page.goto('/#/graph');
  await expect(page.getByRole('heading', { name: '依赖关系图', exact: true })).toBeVisible();
  await page.getByLabel('图项目').selectOption({ label: '[FIXTURE] v05-playwright' });
  await page.getByLabel('按节点类型过滤').selectOption('function');

  await page.getByRole('button', { name: '展开节点 app.chain_01' }).click();
  await expect(page.getByText('局部邻域：2 层', { exact: true })).toBeVisible();
  await expect(page.getByText('python / function', { exact: true })).toBeVisible();
  await expect(page.getByText('签名摘要', { exact: true })).toBeVisible();
  await expect(page.getByText('参数数量', { exact: true })).toBeVisible();
  await expect(page.getByText('解析限制', { exact: true })).toBeVisible();
  await expect(page.getByText('无额外限制', { exact: true })).toBeVisible();
  await expect(page.getByText('未决调用点', { exact: true })).toBeVisible();

  const impactPanel = page.locator('.panel--inset');
  await expect(impactPanel.getByText(/调用边 2 条/)).toBeVisible();
  await expect(impactPanel.getByText(/资产边 1 条/)).toBeVisible();
  await expect(impactPanel.getByText(/未解析调用点/)).toBeVisible();
  await expect(impactPanel.getByText(/ambiguous/)).not.toBeVisible();

  const assetLink = impactPanel.getByRole('link', { name: /打开资产/ }).first();
  await expect(assetLink).toBeVisible();
  await assetLink.click();
  await expect(page.getByRole('heading', { name: '密码资产', exact: true })).toBeVisible();
  await expect(page.getByRole('dialog')).toBeVisible();
});

test('graph asset node opens the exact asset drawer', async ({ page }) => {
  await page.goto('/#/graph');
  await expect(page.getByRole('heading', { name: '依赖关系图', exact: true })).toBeVisible();
  await page.getByLabel('图项目').selectOption({ label: '[FIXTURE] v05-playwright' });
  await page.getByLabel('按节点类型过滤').selectOption('asset');

  const assetNode = page.locator('.graph-node--asset').first();
  await expect(assetNode).toBeVisible();
  await assetNode.click();
  await expect(page.getByRole('button', { name: '返回全图', exact: true })).toBeVisible();

  const assetLink = page.getByRole('link', { name: /打开资产/ }).first();
  await expect(assetLink).toBeVisible();
  await assetLink.click();

  await expect(page.getByRole('heading', { name: '密码资产', exact: true })).toBeVisible();
  const drawer = page.getByRole('dialog');
  await expect(drawer).toBeVisible();
  await expect(drawer.getByRole('heading', { name: '证据', exact: true })).toBeVisible();
  await expect(drawer.getByText(/规则包 crypto\.api\./).first()).toBeVisible();
  await expect(drawer.getByText(/sha256/).first()).toBeVisible();
});

test('asset API failure and empty result stay distinct', async ({ page }) => {
  await page.route('**/api/assets?*', (route) =>
    route.fulfill({
      status: 500,
      contentType: 'application/json',
      body: JSON.stringify({ detail: 'database is locked' }),
    }),
  );
  await page.goto('/#/assets');
  await expect(page.getByText('请求失败', { exact: true })).toBeVisible();
  await expect(page.getByText('database is locked', { exact: true })).toBeVisible();
  await page.unroute('**/api/assets?*');

  await page.route('**/api/assets?*', (route) =>
    route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({
        project_id: null,
        total: 0,
        matched: 0,
        items: [],
        limit: 10,
        offset: 0,
        summary: {
          total: 0,
          current_total: 0,
          historical_total: 0,
          stale_total: 0,
          needs_review: 0,
          unreviewed: 0,
          by_algorithm: {},
          by_usage: {},
          by_operation: {},
          by_library: {},
          by_confidence: {},
          by_finding_status: {},
          by_review_status: {},
        },
        limitation: '默认只列出最新一次启用检测的扫描中仍存在的资产。',
      }),
    }),
  );
  await page.reload();
  await expect(page.getByText(/没有匹配的资产/)).toBeVisible();
});

test('review failure is visible inside the fixed drawer', async ({ page }) => {
  await page.route('**/api/assets/review', (route) =>
    route.fulfill({
      status: 500,
      contentType: 'application/json',
      body: JSON.stringify({ detail: 'review exploded' }),
    }),
  );
  await page.goto('/#/assets');
  await page.getByLabel('资产项目').selectOption({ label: '[FIXTURE] v05-playwright' });
  await page.locator('.asset-table tbody tr').first().getByRole('button', { name: '详情' }).click();

  const drawer = page.getByRole('dialog');
  await expect(drawer).toBeVisible();
  await drawer.getByRole('button', { name: '接受', exact: true }).click();
  await expect(drawer.getByText(/review exploded/)).toBeVisible();
});
