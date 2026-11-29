import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import App from './App';
import type {
  AssetDetail,
  AssetList,
  GraphImpactView,
  GraphView,
  GuomiAssessment,
  GuomiProjectAssessment,
  Health,
  PQCAssessment,
  PQCProjectAssessment,
  Project,
  ScanFindings,
  ScanRun,
  Summary,
} from './types';

/**
 * The UI is only allowed to render numbers that came back from `/api`. These
 * tests therefore drive real components with stub HTTP responses and assert on
 * what is shown - not on static copy.
 */

const HEALTH: Health = {
  status: 'ok',
  version: '0.1.0',
  py_version: '3.13.4',
  platform: 'Windows 11',
  data_dir: 'C:/data/cryptaloom',
  db_path: 'C:/data/cryptaloom/cryptaloom.sqlite3',
  schema_version: 1,
};

const SUMMARY: Summary = {
  projects: { total: 2 },
  scans: { scans_total: 3, scans_finished: 2, scans_active: 0, recent: [] },
  coverage: {
    files_scanned: 7,
    bytes_scanned: 2048,
    languages: { python: 5, c: 2 },
    note: '跨全部已保存扫描累计',
  },
  assets: {
    available: true,
    measured: { total: 12, confirmed: 9, candidate: 3, degraded: 1 },
    note: '统计对象是规则命中条目，不等于去重后的密码资产。',
    limitation: '命中仅表示静态分析发现了该调用点，不表示运行时确实执行到该路径',
  },
  data_dir: 'C:/data/cryptaloom',
  generated_at: '2026-11-20T10:00:00+00:00',
};

const SCAN: ScanRun = {
  scan_id: 'scn_0123456789abcdef01234567',
  project_id: 'prj_0123456789abcdef01234567',
  status: 'completed',
  started_at: '2026-11-20T09:00:00+00:00',
  finished_at: '2026-11-20T09:00:02+00:00',
  scanner_version: '0.1.0',
  summary: { files_scanned: 7, bytes_scanned: 2048, files_skipped: 0, dirs_excluded: 3 },
  errors: [],
  warnings: [],
  scope: {
    scanned_paths: [],
    excluded_paths: [],
    languages: ['python', 'c'],
    file_count: 7,
    total_bytes: 2048,
    truncated: false,
  },
};

const FINDINGS: ScanFindings = {
  scan_id: SCAN.scan_id,
  total: 1,
  matched: 1,
  counts: { by_operation: { sign: 1 } },
  items: [
    {
      finding_id: 'fnd_demo',
      rule_id: 'crypto.api.python.cryptography.rsa_sign',
      rule_pack_id: 'builtin.python',
      rule_version: 1,
      symbol: 'crypto.rsa.private_key.sign',
      algorithm: 'rsa',
      usage: 'digital_signature',
      operation: 'sign',
      parameters: [
        {
          name: 'key_size',
          value: 3072,
          kind: 'literal',
          unknown_reason: null,
          sensitive: false,
        },
      ],
      semantic_basis: ['规则 crypto.api.python.cryptography.rsa_sign 定义本次调用'],
      unknown_fields: [],
      confidence_level: 'C3',
      finding_status: 'confirmed_static',
      review_status: 'unreviewed',
      evidence_types: ['AST_CALL', 'DATA_FLOW'],
      location: { path: 'app.py', line_start: 12, line_end: 12 },
      limitations: ['静态分析无法证明代码在运行时实际执行'],
      degraded: false,
      excerpt_digest: 'sha256:demo',
      excerpt_length: 42,
    },
  ],
  limitation: '命中是静态分析结果，不代表运行时执行',
};

const PROJECT: Project = {
  project_id: 'prj_0123456789abcdef01234567',
  name: 'demo-service',
  root_path: 'C:/work/demo-service',
  is_fixture: false,
  created_at: '2026-11-20T08:00:00+00:00',
  updated_at: '2026-11-20T08:00:00+00:00',
  scan_config: {
    excluded_dirs: [],
    enabled_languages: [],
    analyzers: {},
    max_file_size_bytes: 2097152,
    max_depth: 64,
    follow_symlinks: false,
    respect_gitignore: true,
  },
  platform_info: null,
};

interface Stub {
  readonly status?: number;
  readonly body: unknown;
}

function jsonResponse({ status = 200, body }: Stub) {
  return {
    ok: status < 400,
    status,
    statusText: status === 200 ? 'OK' : 'Error',
    json: () => Promise.resolve(body),
  } as unknown as Response;
}

function installFetch(routes: Array<[RegExp, Stub]>) {
  const fetchMock = vi.fn((input: RequestInfo | URL) => {
    const url = typeof input === 'string' ? input : input instanceof URL ? input.href : input.url;
    for (const [pattern, stub] of routes) {
      if (pattern.test(url)) return Promise.resolve(jsonResponse(stub));
    }
    return Promise.reject(new Error(`unexpected request: ${url}`));
  });
  vi.stubGlobal('fetch', fetchMock);
  return fetchMock;
}

beforeEach(() => {
  window.location.hash = '#/dashboard';
});

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe('Dashboard', () => {
  const inventory = {
    total: 5,
    current_total: 5,
    historical_total: 6,
    stale_total: 1,
    needs_review: 2,
    by_finding_status: { confirmed_static: 5 },
    by_review_status: { unreviewed: 3, needs_review: 2 },
    by_algorithm: { rsa: 3, aes: 2 },
    by_usage: { digital_signature: 3, data_encryption: 2 },
    by_operation: { sign: 3, encrypt: 2 },
    by_library: { cryptography: 5 },
    limitation: '静态分析无法证明运行时执行',
  };

  it('renders real project and de-duplicated asset statistics', async () => {
    installFetch([
      [
        /\/api\/summary$/,
        {
          body: {
            ...SUMMARY,
            asset_inventory: inventory,
            scans: { ...SUMMARY.scans, recent: [SCAN] },
          },
        },
      ],
    ]);

    render(<App />);

    const metric = (label: string): string => {
      const labelNode = screen.getByText(label, { selector: '.stat__label' });
      return labelNode.closest('.stat')?.textContent ?? '';
    };

    await screen.findByText('扫描项目');
    expect(metric('扫描项目')).toContain('2');
    expect(metric('当前资产（最新检测扫描）')).toContain('5');
    expect(metric('当前资产（最新检测扫描）')).toContain('历史资产 1');
    expect(metric('当前资产（最新检测扫描）')).toContain('全部记录 6');
    expect(metric('待复核（needs_review）')).toContain('2');
    expect(metric('最近扫描')).toContain('已完成');
    expect(metric('最近扫描')).toContain('2026-11-20 09:00 UTC');
    expect(screen.getByText(/PQC 迁移评估可在“PQC 评估”页运行/)).toBeInTheDocument();
  });

  it('separates rule hits from de-duplicated assets and keeps disclaimers', async () => {
    installFetch([[/\/api\/summary$/, { body: { ...SUMMARY, asset_inventory: inventory } }]]);

    render(<App />);

    await screen.findByText('检测与扫描记录');
    expect(screen.getByText(/原始命中/)).toHaveTextContent('原始命中 12 条');
    expect(screen.getByText(/原始命中/)).toHaveTextContent('confirmed 9');
    expect(screen.getByText(/原始命中/)).toHaveTextContent('candidate 3');
    expect(screen.getByText(/命中数与上方去重资产数不混用/)).toBeInTheDocument();
    expect(screen.getByText(/不表示运行时确实执行/)).toBeInTheDocument();
  });

  it('says detection is unavailable instead of showing a zero it cannot back', async () => {
    installFetch([
      [
        /\/api\/summary$/,
        {
          body: {
            ...SUMMARY,
            assets: { available: false, reason: '本次运行的服务没有装配规则注册表' },
          },
        },
      ],
    ]);

    render(<App />);

    expect(await screen.findByText(/本服务未启用规则检测/)).toBeInTheDocument();
    expect(screen.getAllByText(/没有装配规则注册表/).length).toBeGreaterThan(0);
  });

  it('shows an empty state when there are no scans yet', async () => {
    installFetch([[/\/api\/summary$/, { body: { ...SUMMARY, projects: { total: 0 } } }]]);

    render(<App />);

    await screen.findByText('最近扫描');
    expect(screen.getByText('无')).toBeInTheDocument();
    expect(screen.getAllByText(/暂无资产统计/).length).toBeGreaterThan(0);
  });

  it('surfaces a request failure instead of rendering placeholder numbers', async () => {
    installFetch([[/\/api\/summary$/, { status: 500, body: { detail: 'database is locked' } }]]);

    render(<App />);

    expect(await screen.findByText('请求失败')).toBeInTheDocument();
    expect(screen.getByText('database is locked')).toBeInTheDocument();
  });
});

describe('Projects', () => {
  it('lists registered projects from the API', async () => {
    installFetch([
      [/\/api\/projects$/, { body: [PROJECT] }],
      [/\/api\/health$/, { body: HEALTH }],
      [/\/api\/settings$/, { body: { values: { default_scan_config: PROJECT.scan_config } } }],
    ]);
    window.location.hash = '#/projects';

    render(<App />);

    expect((await screen.findAllByText('demo-service')).length).toBeGreaterThan(0);
    expect(screen.getByText('C:/work/demo-service')).toBeInTheDocument();
  });

  it('shows an empty state and an add form when no project exists', async () => {
    installFetch([[/\/api\/projects$/, { body: [] }]]);
    window.location.hash = '#/projects';

    render(<App />);

    expect(await screen.findByText(/还没有项目/)).toBeInTheDocument();
    expect(screen.getByLabelText(/项目目录/)).toBeInTheDocument();
  });

  it('reports the server error when adding a duplicate path', async () => {
    installFetch([[/\/api\/projects$/, { status: 409, body: { detail: 'already registered' } }]]);
    window.location.hash = '#/projects';

    render(<App />);
    const input = await screen.findByLabelText(/项目目录/);
    fireEvent.change(input, { target: { value: 'C:/work/demo-service' } });
    fireEvent.click(screen.getByRole('button', { name: '添加项目' }));

    await waitFor(() => {
      expect(screen.getByText('already registered')).toBeInTheDocument();
    });
  });

  it('opens per-project scan configuration and saves the edited value', async () => {
    const updated: Project = {
      ...PROJECT,
      scan_config: { ...PROJECT.scan_config, max_depth: 12 },
    };
    installFetch([
      [/\/api\/projects$/, { body: [PROJECT] }],
      [/\/api\/projects\/.+\/scan-config$/, { body: updated }],
    ]);
    window.location.hash = '#/projects';

    render(<App />);
    fireEvent.click(await screen.findByRole('button', { name: '配置' }));
    const dialog = await screen.findByRole('dialog');
    fireEvent.change(within(dialog).getByLabelText('最大目录深度'), { target: { value: '12' } });
    fireEvent.click(within(dialog).getByRole('button', { name: '保存配置' }));

    expect(await screen.findByText(/已更新 demo-service 的扫描配置/)).toBeInTheDocument();
  });

  it('edits project identity, reads details, and locks the root after a scan', async () => {
    const renamed: Project = { ...PROJECT, name: 'renamed-service' };
    const fetchMock = vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
      const url = typeof input === 'string' ? input : input instanceof URL ? input.href : input.url;
      if (init?.method === 'PATCH' && url.endsWith('/api/projects/prj_0123456789abcdef01234567')) {
        return Promise.resolve(jsonResponse({ body: renamed }));
      }
      if (url.includes('/api/scans/page')) {
        return Promise.resolve(
          jsonResponse({
            body: { total: 1, matched: 1, items: [SCAN], limit: 1, offset: 0 },
          }),
        );
      }
      if (url.endsWith('/api/projects/prj_0123456789abcdef01234567')) {
        return Promise.resolve(jsonResponse({ body: PROJECT }));
      }
      if (url.endsWith('/api/projects')) return Promise.resolve(jsonResponse({ body: [PROJECT] }));
      return Promise.reject(new Error(`unexpected request: ${url}`));
    });
    vi.stubGlobal('fetch', fetchMock);
    window.location.hash = '#/projects';

    render(<App />);
    fireEvent.click(await screen.findByRole('button', { name: '编辑' }));
    const dialog = await screen.findByRole('dialog');
    const root = await within(dialog).findByLabelText('项目目录（绝对路径）');
    await within(dialog).findByText(/1 条 · 已有扫描，根路径不可变更/);
    await waitFor(() => expect(root).toBeDisabled());
    fireEvent.change(within(dialog).getByLabelText('显示名称'), {
      target: { value: 'renamed-service' },
    });
    fireEvent.click(within(dialog).getByRole('button', { name: '保存项目' }));

    expect(await screen.findByText(/已更新项目 renamed-service/)).toBeInTheDocument();
  });
});

describe('Migration route', () => {
  it('opens the dual-target migration plan page', async () => {
    installFetch([
      [/\/api\/projects$/, { body: [PROJECT] }],
      [/\/api\/projects\/.+\/migration-plans$/, { body: [] }],
    ]);
    window.location.hash = '#/migration';

    render(<App />);

    expect(await screen.findByText('双目标迁移计划')).toBeInTheDocument();
    expect(screen.getByText('发现 · 评估 · 迁移验证')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: '迁移计划' })).toHaveAttribute(
      'aria-current',
      'page',
    );
    expect(screen.getByText(/不合并 verdict/)).toBeInTheDocument();
  });

  it('opens the migration validation page', async () => {
    installFetch([[/\/api\/projects$/, { body: [PROJECT] }]]);
    window.location.hash = `#/validation?project=${PROJECT.project_id}`;

    render(<App />);

    expect(await screen.findByText('迁移验证证据')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: '迁移验证' })).toHaveAttribute(
      'aria-current',
      'page',
    );
    expect(screen.getByText(/外部工具缺失会降级为 not_applicable/)).toBeInTheDocument();
  });
});

describe('Scan history', () => {
  it('renders scan status and file counts from the API', async () => {
    installFetch([
      [
        /\/api\/scans\/page/,
        {
          body: {
            total: 1,
            matched: 1,
            items: [{ ...SCAN, deletable: false, delete_block_reason: '最新扫描保留' }],
            limit: 50,
            offset: 0,
          },
        },
      ],
      [/\/api\/scans\/[^/?]+$/, { body: SCAN }],
      [
        /\/api\/scans\/.+\/entries/,
        { body: { total: 0, matched: 0, counts: {}, items: [], limit: 200, offset: 0 } },
      ],
      [/\/api\/scans\/.+\/findings/, { body: FINDINGS }],
    ]);
    window.location.hash = '#/scans';

    render(<App />);

    expect(await screen.findByText('已完成')).toBeInTheDocument();
    expect(screen.getByText('7')).toBeInTheDocument();
  });

  it('shows purpose, parameters, evidence and limitations for each finding', async () => {
    installFetch([
      [
        /\/api\/scans\/page/,
        {
          body: {
            total: 1,
            matched: 1,
            items: [{ ...SCAN, deletable: false, delete_block_reason: '最新扫描保留' }],
            limit: 50,
            offset: 0,
          },
        },
      ],
      [/\/api\/scans\/[^/?]+$/, { body: SCAN }],
      [
        /\/api\/scans\/.+\/entries/,
        { body: { total: 0, matched: 0, counts: {}, items: [], limit: 200, offset: 0 } },
      ],
      [/\/api\/scans\/.+\/findings/, { body: FINDINGS }],
    ]);
    window.location.hash = '#/scans';

    render(<App />);
    fireEvent.click(await screen.findByRole('button', { name: '详情' }));

    expect(await screen.findByText('密码语义命中')).toBeInTheDocument();
    expect(screen.getByText('rsa')).toBeInTheDocument();
    expect(screen.getByText(/key_size=3072/)).toBeInTheDocument();
    expect(screen.getByText(/C3 · confirmed_static · unreviewed/)).toBeInTheDocument();
    expect(screen.getByText(/静态分析无法证明代码在运行时实际执行/)).toBeInTheDocument();
  });

  it('shows an empty state when there are no scans', async () => {
    installFetch([
      [/\/api\/scans\/page/, { body: { total: 0, matched: 0, items: [], limit: 50, offset: 0 } }],
    ]);
    window.location.hash = '#/scans';

    render(<App />);

    expect(await screen.findByText(/还没有扫描记录/)).toBeInTheDocument();
  });
});

const PQC_ASSESSMENT: PQCAssessment = {
  assessment_id: 'pqc_demo00000000000000000001',
  asset_id: 'ast_demo00000000000000000001',
  profile: 'pqc',
  status: 'evaluated',
  rule_pack_id: 'cryptaloom.pqc.migration',
  rule_pack_version: '1.0.0',
  context: {
    data_confidentiality_years: null,
    migration_duration_years: null,
    deployment_protocol: null,
    performance_constraints: [],
    max_signature_bytes: null,
    max_public_key_bytes: null,
    max_ciphertext_bytes: null,
  },
  context_digest: 'sha256:demo',
  context_scope: 'provided',
  exposure: 'quantum_vulnerable',
  verdict: 'migration_recommended',
  migration_status: 'not_started',
  current_compromise_asserted: false,
  rationale: ['RSA 签名属于传统公钥签名路径'],
  risk_factors: [{ factor_id: 'rule_basis', description: '未来量子风险，不表示当前已被攻破' }],
  candidates: [
    {
      algorithm_id: 'ml-dsa',
      parameter_sets: ['ML-DSA-44', 'ML-DSA-65', 'ML-DSA-87'],
      rationale: 'FIPS 204 签名候选',
      preconditions: ['确认协议与互操作'],
      impact_scope: ['component:cmp.auth'],
      tradeoffs: ['尺寸与性能需实测'],
      constraint_checks: [],
      requires_manual_decision: true,
      references: [
        {
          identifier: 'FIPS 204',
          title: 'Module-Lattice-Based Digital Signature Standard',
          version: 'Final, 2024-08-13',
          url: 'https://csrc.nist.gov/pubs/fips/204/final',
        },
      ],
    },
  ],
  impacted_components: ['component:cmp.auth'],
  unknowns: ['migration_duration_years', 'deployment_protocol'],
  manual_review: ['确认签名与验证双方'],
  limitations: ['评估不代表迁移完成'],
  rule: {
    rule_id: 'pqc.signature.rsa',
    rule_version: 1,
    rationale: 'RSA 签名属于传统公钥签名路径',
    references: [
      {
        identifier: 'NIST IR 8547',
        title: 'Transition to Post-Quantum Cryptography Standards',
        version: 'Final, 2026-10',
        url: 'https://csrc.nist.gov/pubs/ir/8547/final',
      },
    ],
  },
};

const GUOMI_ASSESSMENT: GuomiAssessment = {
  assessment_id: 'guomi_demo000000000000000001',
  asset_id: 'ast_demo00000000000000000001',
  profile: 'guomi',
  status: 'evaluated',
  rule_pack_id: 'cryptaloom.guomi.policy',
  rule_pack_version: '1.0.0',
  context: {
    deployment_protocol: null,
    target_runtime: null,
    key_management_constraints: [],
    data_format_constraints: [],
  },
  context_digest: 'sha256:guomi-demo',
  context_scope: 'default',
  exposure: 'traditional_algorithm',
  verdict: 'guomi_candidate',
  compliance_claimed: false,
  sm2_role: null,
  rationale: ['MD5 摘要属于传统哈希路径'],
  candidates: [
    {
      algorithm_id: 'sm3',
      name: 'SM3',
      role: 'hash',
      parameter_sets: ['SM3-256'],
      rationale: 'SM3 摘要候选',
      preconditions: ['确认摘要长度与互操作'],
      impacts: [
        { scope: 'interface', description: '哈希 API 与输出长度需要复核' },
        { scope: 'data_format', description: '已存摘要值和校验格式需要迁移' },
      ],
      tradeoffs: ['输出长度与现网格式可能不同'],
      constraint_checks: [],
      requires_manual_decision: true,
      references: [
        {
          identifier: 'GB/T 32905-2016',
          title: 'SM3 密码杂凑算法',
          version: '2016',
          url: null,
        },
      ],
    },
  ],
  impacted_components: ['component:hash'],
  unknowns: ['deployment_protocol', 'target_runtime'],
  manual_review: ['确认摘要值存储与验证链路'],
  limitations: ['静态工程证据，不认证合规'],
  rule: {
    rule_id: 'guomi.hash.md5',
    rule_version: 1,
    rationale: 'MD5 摘要属于传统哈希路径',
    references: [
      {
        identifier: 'GB/T 32905-2016',
        title: 'SM3 密码杂凑算法',
        version: '2016',
        url: null,
      },
    ],
  },
};

const ASSET: AssetList['items'][number] = {
  asset_id: 'ast_demo00000000000000000001',
  project_id: PROJECT.project_id,
  algorithm_id: 'md5',
  usage_type: 'message_digest',
  operation: 'hash',
  parameters: {},
  component_id: null,
  library_id: 'hashlib',
  source_locations: [{ path: 'hash.py', line_start: 2, line_end: 2 }],
  confidence_level: 'C2',
  finding_status: 'confirmed_static',
  review_status: 'unreviewed',
  first_seen_scan_id: SCAN.scan_id,
  last_seen_scan_id: SCAN.scan_id,
  finding_count: 1,
  unknown_fields: [],
  limitations: ['静态分析无法证明运行时执行'],
  is_current: true,
  pqc_assessment: PQC_ASSESSMENT,
  guomi_assessment: GUOMI_ASSESSMENT,
};

const ASSET_SUMMARY: AssetList['summary'] = {
  project_id: PROJECT.project_id,
  total: 1,
  current_total: 1,
  historical_total: 1,
  stale_total: 0,
  needs_review: 0,
  unreviewed: 1,
  by_algorithm: { md5: 1 },
  by_usage: { message_digest: 1 },
  by_operation: { hash: 1 },
  by_library: { hashlib: 1 },
  by_confidence: { C2: 1 },
  by_finding_status: { confirmed_static: 1 },
  by_review_status: { unreviewed: 1 },
};

const ASSET_LIST: AssetList = {
  project_id: PROJECT.project_id,
  total: 1,
  matched: 1,
  items: [ASSET],
  limit: 10,
  offset: 0,
  summary: ASSET_SUMMARY,
  limitation: '默认只列出最新一次启用检测的扫描中仍存在的资产。',
};

const ASSET_DETAIL: AssetDetail = {
  asset: ASSET,
  findings: FINDINGS.items,
  assessments: {
    pqc: PQC_ASSESSMENT,
    guomi: GUOMI_ASSESSMENT,
  },
  limitation: '静态分析无法证明运行时执行',
};

const GRAPH: GraphView = {
  project_id: PROJECT.project_id,
  built_from_scan: SCAN.scan_id,
  built_at: '2026-11-20T09:00:00+00:00',
  focus_node_id: 'nod_asset',
  depth: 2,
  counts: {
    nodes: 4,
    edges: 3,
    matched_nodes: 4,
    matched_edges: 3,
    by_kind: { project: 1, source_file: 1, asset: 1, algorithm: 1 },
    by_relation: { contains: 2, implements_algorithm: 1 },
  },
  nodes: [
    {
      node_id: 'nod_project',
      kind: 'project',
      key: 'root',
      label: 'demo-service',
      properties: {},
      first_seen_scan_id: SCAN.scan_id,
      last_seen_scan_id: SCAN.scan_id,
    },
    {
      node_id: 'nod_file',
      kind: 'source_file',
      key: 'hash.py',
      label: 'hash.py',
      properties: { asset_ids: ASSET.asset_id },
      first_seen_scan_id: SCAN.scan_id,
      last_seen_scan_id: SCAN.scan_id,
    },
    {
      node_id: 'nod_asset',
      kind: 'asset',
      key: ASSET.asset_id,
      label: 'md5 asset',
      properties: { asset_id: ASSET.asset_id, algorithm_id: 'md5', usage_type: 'message_digest' },
      first_seen_scan_id: SCAN.scan_id,
      last_seen_scan_id: SCAN.scan_id,
    },
    {
      node_id: 'nod_algorithm',
      kind: 'algorithm',
      key: 'md5',
      label: 'md5',
      properties: { algorithm_id: 'md5', asset_ids: ASSET.asset_id },
      first_seen_scan_id: SCAN.scan_id,
      last_seen_scan_id: SCAN.scan_id,
    },
  ],
  edges: [
    {
      edge_id: 'edg_project_file',
      source_id: 'nod_project',
      target_id: 'nod_file',
      relation: 'contains',
      evidence_type: 'SOURCE_TEXT',
      source_uri: 'hash.py',
      path: 'hash.py',
      line_start: 1,
      line_end: 1,
      limitations: [],
      properties: {},
    },
    {
      edge_id: 'edg_file_asset',
      source_id: 'nod_file',
      target_id: 'nod_asset',
      relation: 'contains',
      evidence_type: 'SOURCE_TEXT',
      source_uri: 'hash.py',
      path: 'hash.py',
      line_start: 2,
      line_end: 2,
      limitations: [],
      properties: {},
    },
    {
      edge_id: 'edg_asset_algorithm',
      source_id: 'nod_asset',
      target_id: 'nod_algorithm',
      relation: 'implements_algorithm',
      evidence_type: 'AST_CALL',
      source_uri: 'hash.py',
      path: 'hash.py',
      line_start: 2,
      line_end: 2,
      limitations: [],
      properties: {},
    },
  ],
  truncated: false,
  limitation: '依赖声明不等于使用',
};

const FUNCTION_GRAPH: GraphView = {
  ...GRAPH,
  focus_node_id: 'nod_function_caller',
  depth: 2,
  counts: {
    ...GRAPH.counts,
    nodes: 2,
    edges: 1,
    matched_nodes: 2,
    matched_edges: 1,
    by_kind: { function: 2 },
    by_relation: { calls_function: 1 },
  },
  nodes: [
    {
      node_id: 'nod_function_caller',
      kind: 'function',
      key: 'function:caller',
      label: 'app.caller',
      properties: {
        path: 'app.py',
        language: 'python',
        symbol_kind: 'function',
        signature_fingerprint: 'f00dcafe12345678',
        line_start: 4,
        line_end: 9,
        parameter_count: 1,
        return_type: 'bytes',
        limitations: ['动态分派和反射未解析'],
        call_sites_total: 2,
        call_sites_resolved: 1,
        call_sites_unresolved: 1,
        call_sites_ambiguous: 0,
        call_sites_external: 0,
        unresolved_reasons: 'dynamic_receiver (1)',
      },
      first_seen_scan_id: SCAN.scan_id,
      last_seen_scan_id: SCAN.scan_id,
    },
    {
      node_id: 'nod_function_callee',
      kind: 'function',
      key: 'function:hash_it',
      label: 'app.hash_it',
      properties: {
        path: 'app.py',
        language: 'python',
        symbol_kind: 'function',
        signature_fingerprint: 'beefdead87654321',
        line_start: 1,
        line_end: 2,
        parameter_count: 1,
        limitations: [],
      },
      first_seen_scan_id: SCAN.scan_id,
      last_seen_scan_id: SCAN.scan_id,
    },
  ],
  edges: [
    {
      edge_id: 'edg_call',
      source_id: 'nod_function_caller',
      target_id: 'nod_function_callee',
      relation: 'calls_function',
      evidence_type: 'CALL_GRAPH',
      source_uri: 'app.py',
      path: 'app.py',
      line_start: 5,
      line_end: 5,
      limitations: [],
      properties: {},
    },
  ],
};

const IMPACT: GraphImpactView = {
  project_id: PROJECT.project_id,
  focus_node_id: 'nod_function_caller',
  direction: 'callees',
  requested_depth: 2,
  actual_depth: 1,
  counts: { nodes: 3, edges: 2 },
  nodes: [
    ...FUNCTION_GRAPH.nodes,
    {
      node_id: 'nod_impact_asset',
      kind: 'asset',
      key: ASSET.asset_id,
      label: 'sha256 asset',
      properties: { asset_id: ASSET.asset_id, algorithm_id: 'sha256' },
      first_seen_scan_id: SCAN.scan_id,
      last_seen_scan_id: SCAN.scan_id,
    },
  ],
  edges: [
    ...FUNCTION_GRAPH.edges,
    {
      edge_id: 'edg_uses_asset',
      source_id: 'nod_function_callee',
      target_id: 'nod_impact_asset',
      relation: 'uses_asset',
      evidence_type: 'AST_CALL',
      source_uri: 'app.py',
      path: 'app.py',
      line_start: 2,
      line_end: 2,
      limitations: ['静态调用归属，不代表运行时执行'],
      properties: {},
    },
  ],
  truncated: false,
  unresolved_call_sites: 1,
  ambiguous_call_sites: 0,
};

const CROSS_TU_GRAPH: GraphView = {
  ...FUNCTION_GRAPH,
  nodes: FUNCTION_GRAPH.nodes.map((node) => ({
    ...node,
    properties: { ...node.properties, language: 'cpp' },
  })),
  edges: FUNCTION_GRAPH.edges.map((edge) => ({
    ...edge,
    properties: {
      call_kind: 'direct',
      resolution_reason: 'clang_cross_translation_unit',
    },
  })),
};

const CROSS_TU_IMPACT: GraphImpactView = {
  ...IMPACT,
  edges: IMPACT.edges.map((edge) =>
    edge.relation === 'calls_function'
      ? {
          ...edge,
          properties: {
            ...edge.properties,
            call_kind: 'direct',
            resolution_reason: 'clang_cross_translation_unit',
          },
        }
      : edge,
  ),
};

describe('PQC assessment', () => {
  const projectAssessment: PQCProjectAssessment = {
    project_id: PROJECT.project_id,
    profile: 'pqc',
    status: 'evaluated',
    migration_status: 'not_started',
    rule_pack_id: 'cryptaloom.pqc.migration',
    rule_pack_version: '1.0.0',
    context: PQC_ASSESSMENT.context,
    context_digest: PQC_ASSESSMENT.context_digest,
    context_scope: 'provided',
    total: 1,
    returned: 1,
    limit: 50,
    offset: 0,
    verdict_counts: { migration_recommended: 1 },
    exposure_counts: { quantum_vulnerable: 1 },
    items: [PQC_ASSESSMENT],
    limitation: 'PQC 评估不是迁移完成证明。',
  };

  it('runs a real project assessment with the entered context', async () => {
    window.location.hash = '#/pqc';
    const fetchMock = installFetch([
      [/\/api\/projects$/, { body: [PROJECT] }],
      [/\/api\/projects\/.+\/assessments\/pqc/, { body: projectAssessment }],
    ]);

    render(<App />);
    const projectSelect = await screen.findByLabelText('PQC 评估项目');
    await waitFor(() => expect(projectSelect).toHaveValue(PROJECT.project_id));
    fireEvent.change(screen.getByLabelText('数据保密年限'), { target: { value: '12' } });
    fireEvent.change(screen.getByLabelText('部署协议'), { target: { value: 'TLS 1.3' } });
    fireEvent.click(screen.getByRole('button', { name: '运行评估' }));

    expect(await screen.findByText('迁移状态')).toBeInTheDocument();
    expect(screen.getByText('尚未开始')).toBeInTheDocument();
    expect(screen.getByText('ml-dsa')).toBeInTheDocument();
    expect(screen.getByText(/migration_duration_years, deployment_protocol/)).toBeInTheDocument();
    expect(screen.getByText('pqc.signature.rsa')).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalled();
  });

  it('keeps empty context as null and shows the API failure', async () => {
    window.location.hash = '#/pqc';
    installFetch([
      [/\/api\/projects$/, { body: [PROJECT] }],
      [
        /\/api\/projects\/.+\/assessments\/pqc/,
        { status: 503, body: { detail: 'database is locked' } },
      ],
    ]);

    render(<App />);
    const projectSelect = await screen.findByLabelText('PQC 评估项目');
    await waitFor(() => expect(projectSelect).toHaveValue(PROJECT.project_id));
    fireEvent.click(screen.getByRole('button', { name: '运行评估' }));

    expect(await screen.findByText('database is locked')).toBeInTheDocument();
  });
});

describe('Guomi assessment', () => {
  const projectAssessment: GuomiProjectAssessment = {
    project_id: PROJECT.project_id,
    profile: 'guomi',
    status: 'evaluated',
    compliance_claimed: false,
    rule_pack_id: 'cryptaloom.guomi.policy',
    rule_pack_version: '1.0.0',
    context: GUOMI_ASSESSMENT.context,
    context_digest: GUOMI_ASSESSMENT.context_digest,
    context_scope: 'provided',
    total: 1,
    returned: 1,
    limit: 50,
    offset: 0,
    verdict_counts: { guomi_candidate: 1 },
    exposure_counts: { traditional_algorithm: 1 },
    items: [GUOMI_ASSESSMENT],
    limitation: 'Guomi 评估不是合规认证。',
  };

  it('runs the independent Guomi profile and renders candidates and impacts', async () => {
    window.location.hash = '#/guomi';
    const fetchMock = installFetch([
      [/\/api\/projects$/, { body: [PROJECT] }],
      [/\/api\/projects\/.+\/assessments\/guomi/, { body: projectAssessment }],
    ]);

    render(<App />);
    const projectSelect = await screen.findByLabelText('Guomi 评估项目');
    await waitFor(() => expect(projectSelect).toHaveValue(PROJECT.project_id));
    fireEvent.change(screen.getByLabelText('Guomi 部署协议'), {
      target: { value: 'TLCP 1.1' },
    });
    fireEvent.change(screen.getByLabelText('目标运行时'), { target: { value: 'gmssl' } });
    fireEvent.change(screen.getByLabelText('密钥管理约束'), {
      target: { value: 'hsm-required' },
    });
    fireEvent.click(screen.getByRole('button', { name: '运行评估' }));

    expect(await screen.findByText('合规声明')).toBeInTheDocument();
    expect(screen.getByText('guomi_candidate')).toBeInTheDocument();
    expect(screen.getByText('sm3')).toBeInTheDocument();
    expect(screen.getByText('guomi.hash.md5')).toBeInTheDocument();
    expect(screen.getByText('接口')).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalled();
  });

  it('shows the API failure instead of a placeholder assessment', async () => {
    window.location.hash = '#/guomi';
    installFetch([
      [/\/api\/projects$/, { body: [PROJECT] }],
      [
        /\/api\/projects\/.+\/assessments\/guomi/,
        { status: 503, body: { detail: 'rules unavailable' } },
      ],
    ]);

    render(<App />);
    const projectSelect = await screen.findByLabelText('Guomi 评估项目');
    await waitFor(() => expect(projectSelect).toHaveValue(PROJECT.project_id));
    fireEvent.click(screen.getByRole('button', { name: '运行评估' }));

    expect(await screen.findByText('rules unavailable')).toBeInTheDocument();
  });
});

describe('Graph asset navigation', () => {
  it('opens the exact asset drawer from an asset node instead of a filtered list', async () => {
    window.location.hash = '#/graph';
    const fetchMock = installFetch([
      [/\/api\/projects$/, { body: [PROJECT] }],
      [/\/api\/projects\/.+\/graph/, { body: GRAPH }],
    ]);

    render(<App />);
    await screen.findByText('依赖关系图');
    await waitFor(() => {
      expect(
        fetchMock.mock.calls.some(([input]) => {
          const url =
            typeof input === 'string' ? input : input instanceof URL ? input.href : input.url;
          return url.includes('node_limit=400&edge_limit=800');
        }),
      ).toBe(true);
    });
    fireEvent.click(await screen.findByRole('button', { name: '展开节点 md5 asset' }));

    const link = await screen.findByRole('link', { name: /打开资产/ });
    expect(link).toHaveAttribute(
      'href',
      `#/assets?project=${PROJECT.project_id}&asset=${ASSET.asset_id}`,
    );
  });

  it('shows directed call impact and unresolved counts for a function node', async () => {
    window.location.hash = '#/graph';
    const fetchMock = installFetch([
      [/\/api\/projects$/, { body: [PROJECT] }],
      [/\/api\/projects\/.+\/graph\/impact\/nod_function_caller/, { body: IMPACT }],
      [/\/api\/projects\/.+\/graph\?/, { body: FUNCTION_GRAPH }],
    ]);

    render(<App />);
    await screen.findByText('依赖关系图');
    expect(screen.queryByText('跨 TU')).not.toBeInTheDocument();
    fireEvent.click(await screen.findByRole('button', { name: '展开节点 app.caller' }));

    expect(await screen.findByText('调用影响')).toBeInTheDocument();
    expect(await screen.findByText('f00dcafe12345678')).toBeInTheDocument();
    expect(screen.getByText('动态分派和反射未解析')).toBeInTheDocument();
    expect(screen.getByText('未决调用点')).toBeInTheDocument();
    expect(screen.getByText('未决原因')).toBeInTheDocument();
    expect(screen.getByText('dynamic_receiver (1)')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: '查看调用者' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: '查看双向影响' })).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: '查看被调用者' }));
    expect(await screen.findByText(/未解析调用点 1/)).toBeInTheDocument();
    expect((await screen.findAllByText('app.hash_it')).length).toBeGreaterThan(0);
    expect(await screen.findByRole('link', { name: /打开资产/ })).toHaveAttribute(
      'href',
      `#/assets?project=${PROJECT.project_id}&asset=${ASSET.asset_id}`,
    );
    expect(await screen.findByText(/调用边 1 条/)).toBeInTheDocument();
    expect(
      fetchMock.mock.calls.some(([input]) => {
        const url =
          typeof input === 'string' ? input : input instanceof URL ? input.href : input.url;
        return (
          url.includes('/graph/impact/nod_function_caller') && url.includes('direction=callees')
        );
      }),
    ).toBe(true);
  });

  it('marks clang cross-translation-unit call edges in the graph and impact list', async () => {
    window.location.hash = '#/graph';
    installFetch([
      [/\/api\/projects$/, { body: [PROJECT] }],
      [/\/api\/projects\/.+\/graph\/impact\/nod_function_caller/, { body: CROSS_TU_IMPACT }],
      [/\/api\/projects\/.+\/graph\?/, { body: CROSS_TU_GRAPH }],
    ]);

    const { container } = render(<App />);
    await screen.findByText('依赖关系图');
    fireEvent.click(await screen.findByRole('button', { name: '展开节点 app.caller' }));

    expect(await screen.findByText('调用影响')).toBeInTheDocument();
    await waitFor(() => expect(screen.getAllByText('跨 TU')).toHaveLength(2));
    for (const badge of screen.getAllByText('跨 TU')) {
      expect(badge).toHaveAttribute('title', '由 clang 跨翻译单元解析');
    }
    expect(container.querySelector('.graph-edge--cross-tu')).toBeInTheDocument();
  });
});

describe('Assets review and fixture states', () => {
  it('requests the selected page size', async () => {
    window.location.hash = `#/assets?project=${PROJECT.project_id}`;
    const pagedList: AssetList = {
      ...ASSET_LIST,
      total: 25,
      matched: 25,
      summary: { ...ASSET_SUMMARY, total: 25, current_total: 25, historical_total: 25 },
    };
    const fetchMock = installFetch([
      [/\/api\/projects$/, { body: [PROJECT] }],
      [/\/api\/assets\?/, { body: pagedList }],
      [/\/api\/scans\?/, { body: [SCAN] }],
    ]);

    render(<App />);
    await screen.findByText(/显示 1–1/);
    fireEvent.change(screen.getByLabelText('每页资产数量'), { target: { value: '25' } });

    await waitFor(() =>
      expect(
        fetchMock.mock.calls.some(([input]) => {
          const url =
            typeof input === 'string' ? input : input instanceof URL ? input.href : input.url;
          return (
            url.includes('/api/assets?') && url.includes('limit=25') && url.includes('offset=0')
          );
        }),
      ).toBe(true),
    );
  });

  it('closes the drawer on Escape and returns focus to the trigger', async () => {
    window.location.hash = `#/assets?project=${PROJECT.project_id}`;
    installFetch([
      [/\/api\/projects$/, { body: [PROJECT] }],
      [/\/api\/assets\/ast_/, { body: ASSET_DETAIL }],
      [/\/api\/assets\?/, { body: ASSET_LIST }],
      [/\/api\/scans\?/, { body: [SCAN] }],
    ]);

    render(<App />);
    await screen.findByText('md5');
    const trigger = screen.getByRole('button', { name: '详情' });
    trigger.focus();
    fireEvent.click(trigger);
    const dialog = await screen.findByRole('dialog');
    expect(dialog.contains(document.activeElement)).toBe(true);

    fireEvent.keyDown(document, { key: 'Escape' });
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
    expect(trigger).toHaveFocus();
  });

  it('resets pagination when the sort changes', async () => {
    window.location.hash = `#/assets?project=${PROJECT.project_id}`;
    const pagedList: AssetList = {
      ...ASSET_LIST,
      total: 25,
      matched: 25,
      summary: {
        ...ASSET_SUMMARY,
        total: 25,
        current_total: 25,
        historical_total: 25,
      },
    };
    const fetchMock = installFetch([
      [/\/api\/projects$/, { body: [PROJECT] }],
      [/\/api\/assets\?/, { body: pagedList }],
      [/\/api\/scans\?/, { body: [SCAN] }],
    ]);

    render(<App />);
    await screen.findByText(/显示 1–1/);
    fireEvent.click(screen.getByRole('button', { name: '下一页' }));
    await waitFor(() =>
      expect(
        fetchMock.mock.calls.some(([input]) => {
          const url =
            typeof input === 'string' ? input : input instanceof URL ? input.href : input.url;
          return url.includes('/api/assets?') && url.includes('offset=10');
        }),
      ).toBe(true),
    );

    fireEvent.change(screen.getByLabelText('资产排序'), { target: { value: 'usage' } });

    await waitFor(() =>
      expect(
        fetchMock.mock.calls.some(([input]) => {
          const url =
            typeof input === 'string' ? input : input instanceof URL ? input.href : input.url;
          return (
            url.includes('/api/assets?') && url.includes('sort=usage') && url.includes('offset=0')
          );
        }),
      ).toBe(true),
    );
  });

  it('shows a review failure inside the drawer instead of hiding it behind the overlay', async () => {
    window.location.hash = `#/assets?project=${PROJECT.project_id}`;
    installFetch([
      [/\/api\/projects$/, { body: [PROJECT] }],
      [/\/api\/assets\/review$/, { status: 500, body: { detail: 'review exploded' } }],
      [/\/api\/assets\/ast_/, { body: ASSET_DETAIL }],
      [/\/api\/assets\?/, { body: ASSET_LIST }],
      [/\/api\/scans\?/, { body: [SCAN] }],
    ]);

    render(<App />);
    await screen.findByText('md5');
    fireEvent.click(screen.getByRole('button', { name: '详情' }));

    const dialog = await screen.findByRole('dialog');
    expect(within(dialog).getByText('资产详情')).toBeInTheDocument();
    fireEvent.click(within(dialog).getByRole('button', { name: '接受' }));

    await waitFor(() => {
      expect(within(dialog).getAllByText(/review exploded/).length).toBeGreaterThan(0);
    });
  });

  it('labels a fixture project before any result can be mistaken for user data', async () => {
    const fixtureProject: Project = {
      ...PROJECT,
      name: '[FIXTURE] v05-playwright',
      is_fixture: true,
    };
    window.location.hash = `#/assets?project=${PROJECT.project_id}`;
    installFetch([
      [/\/api\/projects$/, { body: [fixtureProject] }],
      [/\/api\/assets\?/, { body: { ...ASSET_LIST, items: [], matched: 0, total: 0 } }],
      [/\/api\/scans\?/, { body: [SCAN] }],
    ]);

    render(<App />);
    expect(await screen.findByText(/是测试 fixture/)).toBeInTheDocument();
    expect(screen.getAllByText('[FIXTURE] v05-playwright').length).toBeGreaterThan(0);
  });
});
