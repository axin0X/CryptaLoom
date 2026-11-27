import { fireEvent, render, screen } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { Validation } from './Validation';
import type {
  Project,
  ScanComparison,
  ScanPage,
  ScanRun,
  ToolCapability,
  ValidationPlanView,
  ValidationRunRecord,
  ValidationTaskDetail,
} from '../types';

const PROJECT: Project = {
  project_id: 'prj_validation',
  name: 'validation-demo',
  root_path: 'C:/work/validation-demo',
  is_fixture: false,
  created_at: '2026-11-22T08:00:00+00:00',
  updated_at: '2026-11-22T08:00:00+00:00',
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

const TOOLS: ToolCapability[] = [
  {
    adapter_id: 'openssl',
    display_name: 'OpenSSL',
    executable: 'C:/Program Files/Git/usr/bin/openssl.exe',
    version: 'OpenSSL 3.5.5 27 Jan 2026',
    status: 'available',
    signature_algorithms: ['ML-DSA-65', 'RSA', 'SM2'],
    kem_algorithms: ['ML-KEM-768'],
    supported_tests: ['signature', 'encryption', 'kem', 'protocol_handshake'],
    probe_commands: [],
    limitations: ['能力来自版本与算法/帮助探测；实际用例仍可能因构建差异失败。'],
    detected_at: '2026-11-22T08:00:00+00:00',
  },
  {
    adapter_id: 'gmssl',
    display_name: 'GmSSL',
    executable: null,
    version: null,
    status: 'missing',
    signature_algorithms: [],
    kem_algorithms: [],
    supported_tests: [],
    probe_commands: [],
    limitations: ['未在 PATH、环境变量或常见安装位置发现 GmSSL；未执行任何功能测试。'],
    detected_at: '2026-11-22T08:00:00+00:00',
  },
];

const PLAN: ValidationPlanView = {
  project_id: PROJECT.project_id,
  plan_id: 'mplan_demo',
  plan_version: 1,
  generated_at: '2026-11-22T08:00:00+00:00',
  tasks: [
    {
      validation_task_id: 'vtask_1',
      plan_task_id: 'task_1',
      asset_id: 'ast_rsa',
      plan_target: 'pqc',
      plan_task_kind: 'candidate_review',
      template_id: 'signature-roundtrip-v1',
      test_type: 'signature',
      target: {
        asset_id: 'ast_rsa',
        source_algorithm: 'rsa',
        usage_type: 'digital_signature',
        target_family: 'ml-dsa',
        parameter_set: 'ML-DSA-65',
      },
      status: 'not_started',
      evidence_status: 'not_started',
      latest_run_id: null,
      run_count: 0,
      reason: null,
      scope: {
        covered_cases: ['ml-dsa/ML-DSA-65 签名生成', 'ml-dsa/ML-DSA-65 签名生成'],
        not_covered: ['侧信道、性能、随机源质量和大规模并发未验证。'],
        statement: '测试通过只描述记录的环境、工具版本和所列用例，不是全系统安全结论。',
        system_security_claimed: false,
      },
      limitations: ['证书链未验证。'],
    },
    {
      validation_task_id: 'vtask_2',
      plan_task_id: 'task_2',
      asset_id: 'ast_design',
      plan_target: 'shared',
      plan_task_kind: 'design',
      template_id: 'not-applicable-v1',
      test_type: null,
      target: null,
      status: 'not_applicable',
      evidence_status: 'not_applicable',
      latest_run_id: null,
      run_count: 0,
      reason: '设计任务不执行代码或配置修改，没有适用的功能测试。',
      scope: {
        covered_cases: [],
        not_covered: ['设计任务不执行代码或配置修改，没有适用的功能测试。'],
        statement: '测试通过只描述记录的环境、工具版本和所列用例，不是全系统安全结论。',
        system_security_claimed: false,
      },
      limitations: [],
    },
  ],
  summary: {
    total: 2,
    status_counts: {
      not_started: 1,
      not_applicable: 1,
      passed: 0,
      failed: 0,
      partial: 0,
      running: 0,
    },
    evidence_counts: {
      not_started: 1,
      not_applicable: 1,
      passed: 0,
      failed: 0,
      partial: 0,
      running: 0,
    },
  },
  tools: TOOLS,
  scope: {
    covered_cases: ['尚无验证运行；状态为 not_started，不推断任何安全结论。'],
    not_covered: ['尚无验证运行；状态为 not_started，不推断任何安全结论。'],
    statement: '测试通过只描述记录的环境、工具版本和所列用例，不是全系统安全结论。',
    system_security_claimed: false,
  },
  limitations: ['验证结论只适用于记录的环境、工具版本和明确列出的用例；不是全系统安全结论。'],
};

const RUN: ValidationRunRecord = {
  run_id: 'vrun_1',
  validation_task_id: 'vtask_1',
  project_id: PROJECT.project_id,
  plan_id: 'mplan_demo',
  plan_version: 1,
  task_id: 'task_1',
  template_id: 'signature-roundtrip-v1',
  test_type: 'signature',
  adapter_id: 'openssl',
  target: {
    asset_id: 'ast_rsa',
    source_algorithm: 'rsa',
    usage_type: 'digital_signature',
    target_family: 'ml-dsa',
    parameter_set: 'ML-DSA-65',
  },
  status: 'passed',
  evidence_status: 'partial',
  input: {
    input_revision: 'signature-message-v1',
    message_digest: 'sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa',
    message_length: 44,
  },
  environment: {
    platform: {
      system: 'Windows',
      release: '11',
      machine: 'AMD64',
      python_version: '3.13.4',
    },
    captured_at: '2026-11-22T08:00:00+00:00',
    tools: TOOLS,
    notes: ['环境由每次运行捕获。'],
  },
  commands: [
    {
      purpose: '生成签名密钥',
      argv: ['C:/Program Files/Git/usr/bin/openssl.exe', 'genpkey', '-algorithm', 'ML-DSA-65'],
      exit_code: 0,
      expected_exit_code: 0,
      outcome: 'success',
      timed_out: false,
      stdout_digest: 'sha256:bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb',
      stderr_digest: 'sha256:cccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccc',
      stdout_summary: '私钥已写入 <tmp>/private.pem',
      stderr_summary: '',
    },
  ],
  checks: [
    {
      check_id: 'key_generated',
      description: '生成签名私钥和公钥',
      passed: true,
      observed: '私钥已生成',
    },
    {
      check_id: 'signature_verified',
      description: '原始消息验签成功',
      passed: true,
      observed: 'verify ok',
    },
  ],
  scope: {
    covered_cases: ['ml-dsa/ML-DSA-65 签名生成', 'ml-dsa/ML-DSA-65 原始消息验签成功'],
    not_covered: ['证书链、应用协议中的密钥生命周期和信任锚未验证。'],
    statement: '测试通过只描述记录的环境、工具版本和所列用例，不是全系统安全结论。',
    system_security_claimed: false,
  },
  limitations: ['功能测试通过但迁移差异缺失、未完成或未确认目标资产，证据只能是 partial。'],
  network_target: null,
  comparison: null,
  result_summary:
    'signature-roundtrip-v1 在 OpenSSL 3.5.5 上通过 2/2 项检查；输入版本 signature-message-v1。',
  error: null,
  log_digest: 'sha256:dddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddd',
  started_at: '2026-11-22T08:00:00+00:00',
  finished_at: '2026-11-22T08:00:01+00:00',
};

const DETAIL: ValidationTaskDetail = {
  task: {
    ...PLAN.tasks[0]!,
    status: 'passed',
    evidence_status: 'partial',
    latest_run_id: 'vrun_1',
    run_count: 1,
  },
  runs: [RUN],
};

const SCAN_BEFORE: ScanRun = {
  scan_id: 'scn_before_0000000000000000',
  project_id: PROJECT.project_id,
  status: 'completed',
  started_at: '2026-11-22T07:00:00+00:00',
  finished_at: '2026-11-22T07:00:02+00:00',
  scanner_version: '1.2.0',
  summary: { files_scanned: 4, bytes_scanned: 1024 },
  errors: [],
  warnings: [],
  scope: {
    scanned_paths: ['src'],
    excluded_paths: [],
    languages: ['python'],
    file_count: 1,
    total_bytes: 1024,
    truncated: false,
  },
};

const SCAN_AFTER: ScanRun = {
  ...SCAN_BEFORE,
  scan_id: 'scn_after_00000000000000000',
  started_at: '2026-11-22T09:00:00+00:00',
  finished_at: '2026-11-22T09:00:02+00:00',
};

const SCAN_PAGE: ScanPage = {
  total: 2,
  matched: 2,
  items: [
    { ...SCAN_AFTER, deletable: false, delete_block_reason: '最新扫描基线' },
    { ...SCAN_BEFORE, deletable: true, delete_block_reason: null },
  ],
  limit: 100,
  offset: 0,
};

const COMPARISON: ScanComparison = {
  before_scan_id: SCAN_BEFORE.scan_id,
  after_scan_id: SCAN_AFTER.scan_id,
  before_status: 'completed',
  after_status: 'completed',
  migrated: [
    {
      source: {
        asset_id: 'ast_rsa',
        algorithm_id: 'rsa',
        usage_type: 'digital_signature',
        paths: ['src/sign.py'],
      },
      target: {
        asset_id: 'ast_mldsa',
        algorithm_id: 'ml-dsa',
        usage_type: 'digital_signature',
        paths: ['src/sign.py'],
      },
      shared_paths: ['src/sign.py'],
    },
  ],
  remaining: [],
  uncovered: [],
  new: [],
  removed: [],
  coverage_complete: true,
  limitations: ['migrated 只表示同一路径上算法发生变化，不证明迁移由操作者完成。'],
  computed_at: '2026-11-22T09:01:00+00:00',
};

function response(payload: unknown): Response {
  return {
    ok: true,
    status: 200,
    statusText: 'OK',
    json: () => Promise.resolve(payload),
  } as Response;
}

function installFetch() {
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url =
      typeof input === 'string' ? input : input instanceof URL ? input.toString() : input.url;
    const method = init?.method ?? 'GET';
    if (url.endsWith('/api/projects')) return response([PROJECT]);
    if (url.startsWith('/api/validation/tools')) return response(TOOLS);
    if (url.includes('/api/scans/page')) return response(SCAN_PAGE);
    if (url.endsWith('/validation/compare') && method === 'POST') return response(COMPARISON);
    if (url.endsWith('/api/projects/prj_validation/validation-plans/1?refresh_tools=false')) {
      return response(PLAN);
    }
    if (url.endsWith('/validation-plans/1/tasks/vtask_1/run') && method === 'POST') {
      return response(RUN);
    }
    if (url.endsWith('/validation-plans/1/tasks/vtask_1')) return response(DETAIL);
    return Promise.reject(new Error(`unexpected request: ${method} ${url}`));
  });
  vi.stubGlobal('fetch', fetchMock);
}

beforeEach(() => {
  window.location.hash = '#/validation?project=prj_validation';
  installFetch();
});

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe('Validation', () => {
  it('shows tool capabilities, task states and recorded run evidence', async () => {
    render(<Validation />);

    expect(await screen.findByText('validation-demo')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: '加载验证计划' }));

    expect(await screen.findByText('OpenSSL 3.5.5 27 Jan 2026')).toBeInTheDocument();
    expect(screen.getByText('GmSSL')).toBeInTheDocument();
    expect(screen.getAllByText('不适用').length).toBeGreaterThan(0);
    expect(screen.getByText('ml-dsa / ML-DSA-65')).toBeInTheDocument();
    expect(screen.getByText(/不构成全系统安全或合规结论/)).toBeInTheDocument();

    fireEvent.click(screen.getAllByRole('button', { name: '选择 / 查看' })[0]!);
    expect(await screen.findByText('任务历史')).toBeInTheDocument();
    expect(screen.getByText(/已保存 1 次运行/)).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: '运行并保存证据' }));
    expect(await screen.findByText('最近一次运行')).toBeInTheDocument();
    expect(screen.getByText('执行命令')).toBeInTheDocument();
    expect(screen.getAllByText('检查项').length).toBeGreaterThan(0);
    expect(screen.getByText(/OpenSSL 3.5.5 上通过 2\/2 项检查/)).toBeInTheDocument();
    expect(screen.getByText(/迁移差异缺失/)).toBeInTheDocument();
    expect(screen.getAllByText('测试通过').length).toBeGreaterThan(0);
    expect(screen.getAllByText('部分证据', { selector: '.badge' }).length).toBeGreaterThan(0);
  });

  it('compares two scans from the project history and explains migrated assets', async () => {
    render(<Validation />);

    expect(await screen.findByText('validation-demo')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: '加载验证计划' }));
    expect(await screen.findByText('跨扫描比较')).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText('比较的 before 扫描'), {
      target: { value: SCAN_BEFORE.scan_id },
    });
    fireEvent.change(screen.getByLabelText('比较的 after 扫描'), {
      target: { value: SCAN_AFTER.scan_id },
    });
    fireEvent.click(screen.getByRole('button', { name: '比较资产差异' }));

    expect(
      await screen.findByText(`比较结果 · ${SCAN_BEFORE.scan_id} → ${SCAN_AFTER.scan_id}`),
    ).toBeInTheDocument();
    expect(screen.getByText('已迁移候选')).toBeInTheDocument();
    expect(screen.getByText('rsa')).toBeInTheDocument();
    expect(screen.getByText('ml-dsa')).toBeInTheDocument();
    expect(screen.getByText(/不证明迁移由操作者完成/)).toBeInTheDocument();
  });
});
