import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { api } from '../api';
import { Guomi } from './Guomi';
import type {
  GuomiAssessment,
  GuomiEvidenceReport,
  GuomiProjectAssessment,
  GuomiStandardCatalog,
  GuomiStandardEntry,
  Project,
} from '../types';

const PROJECT: Project = {
  project_id: 'prj_guomi',
  name: 'guomi-demo',
  root_path: 'C:/work/guomi-demo',
  is_fixture: false,
  created_at: '2026-11-21T08:00:00+00:00',
  updated_at: '2026-11-21T08:00:00+00:00',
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

function standard(
  standardId: string,
  title: string,
  role: GuomiStandardEntry['role'],
  status: GuomiStandardEntry['status'] = 'current',
): GuomiStandardEntry {
  return {
    standard_id: standardId,
    title,
    kind: role === 'algorithm' ? 'industry' : 'national',
    role,
    status,
    published_at: '2021-03-09',
    effective_at: '2021-10-01',
    replaces: [],
    scope: '标准适用范围。',
    source_url: `https://example.test/${standardId}`,
    verified_at: '2026-11-27',
    notes: [],
  };
}

const CATALOG: GuomiStandardCatalog = {
  catalog_id: 'cryptaloom.guomi.standards',
  catalog_version: '1.0.0',
  verification_date: '2026-11-27',
  description: '只收录标准编号、状态和官方来源，不复制标准正文。',
  standards: [
    standard('GB/T 39786-2021', '信息安全技术 信息系统密码应用基本要求', 'requirements'),
    standard('GB/T 43206-2023', '信息安全技术 信息系统密码应用测评要求', 'testing'),
    standard('GM/T 0015-2023', '数字证书格式', 'certificate', 'superseded'),
  ],
};

const REPORT: GuomiEvidenceReport = {
  report_id: 'gmev_demo',
  project_id: PROJECT.project_id,
  profile: 'guomi_evidence',
  status: 'evaluated',
  compliance_claimed: false,
  catalog_id: CATALOG.catalog_id,
  catalog_version: CATALOG.catalog_version,
  mapping_id: 'cryptaloom.guomi.evidence_mapping',
  mapping_version: '1.0.0',
  requirements_standard_id: 'GB/T 39786-2021',
  assessment_standard_ids: ['GB/T 43206-2023'],
  process_standard_ids: ['GM/T 0116-2021'],
  context: {
    system_level: 3,
    source_assets: 'project_assets',
    certificate_input: false,
    tlcp_input: false,
    tools_probed: false,
  },
  context_digest: 'sha256:0123456789abcdef',
  input_digest: 'sha256:fedcba9876543210',
  scope: {
    source_asset_count: 1,
    certificate_status: 'not_requested',
    certificate_count: 0,
    tlcp_status: 'not_requested',
    tlcp_config_count: 0,
    tlcp_error_count: 0,
    tools_probed: false,
    tool_available: [],
    note: '范围由项目资产和显式输入决定。',
  },
  total_controls: 3,
  status_counts: {
    evidence_observed: 1,
    manual_review: 1,
    no_evidence_in_scope: 0,
    not_assessable: 1,
  },
  items: [
    {
      control_id: 'app.user_auth',
      title: '应用系统用户身份鉴别',
      layer: 'application_data',
      requirement: '采用密码技术对登录用户进行身份鉴别。',
      standard_id: 'GB/T 39786-2021',
      clause: '8.4.a',
      level: 3,
      strength: '应',
      status: 'evidence_observed',
      coverage: 'full',
      evidence: [
        {
          kind: 'asset',
          ref_id: 'ast_0123456789abcdef01234567',
          summary: 'SM2 签名资产',
          evidence_role: 'direct',
          confidence: 'C2',
        },
      ],
      scope: ['source_assets=1'],
      limitations: ['静态调用不能证明登录路径实际生效。'],
      manual_review: ['确认失败处理策略。'],
      rationale: '存在直接 SM2 签名证据。',
      not_assessable_reason: null,
    },
    {
      control_id: 'network.transport.confidentiality',
      title: '通信过程中重要数据机密性',
      layer: 'network_communication',
      requirement: '采用密码技术保证通信过程中数据的机密性。',
      standard_id: 'GB/T 39786-2021',
      clause: '8.2.c',
      level: 3,
      strength: '应',
      status: 'manual_review',
      coverage: 'partial',
      evidence: [],
      scope: ['tlcp_configs=not_requested'],
      limitations: ['未提供 TLCP 配置。'],
      manual_review: ['确认密码套件和实际握手。'],
      rationale: '当前输入不足以定性。',
      not_assessable_reason: null,
    },
    {
      control_id: 'device.executable_integrity',
      title: '重要可执行程序完整性',
      layer: 'device_compute',
      requirement: '对重要可执行程序进行完整性保护。',
      standard_id: 'GB/T 39786-2021',
      clause: '8.3.f',
      level: 3,
      strength: '宜',
      status: 'not_assessable',
      coverage: 'none',
      evidence: [],
      scope: [],
      limitations: ['源码静态证据不能证明发布物完整性。'],
      manual_review: ['需要代码签名或发布流水线证据。'],
      rationale: '当前输入不足以评估该控制项。',
      not_assessable_reason: '缺少发布链或运行时校验证据',
    },
  ],
  limitation: '本报告只做技术证据映射，不是 GB/T 43206-2023 或密评结论。',
};

function response(body: unknown, status = 200) {
  return {
    ok: status < 400,
    status,
    statusText: status === 200 ? 'OK' : 'Error',
    json: () => Promise.resolve(body),
  } as unknown as Response;
}

beforeEach(() => {
  window.location.hash = '#/guomi';
});

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe('Guomi', () => {
  it('shows the traceable standards catalog and renders a read-only evidence mapping', async () => {
    const calls: Array<{ url: string; method: string; body: string | null }> = [];
    const fetchMock = vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
      const url = typeof input === 'string' ? input : input instanceof URL ? input.href : input.url;
      const method = init?.method ?? 'GET';
      calls.push({ url, method, body: typeof init?.body === 'string' ? init.body : null });
      if (url.endsWith('/api/projects')) return Promise.resolve(response([PROJECT]));
      if (url.endsWith('/api/standards/guomi')) return Promise.resolve(response(CATALOG));
      if (url.includes('/assessments/guomi-evidence')) {
        const level = Number(new URL(url, 'http://localhost').searchParams.get('level') ?? '3');
        return Promise.resolve(
          response({
            ...REPORT,
            context: { ...REPORT.context, system_level: level === 4 ? 4 : 3 },
          }),
        );
      }
      return Promise.reject(new Error(`unexpected request: ${method} ${url}`));
    });
    vi.stubGlobal('fetch', fetchMock);

    render(<Guomi />);
    expect(await screen.findByText('国密适配评估')).toBeInTheDocument();
    expect(await screen.findByText('guomi-demo')).toBeInTheDocument();
    expect(await screen.findByText(/查看 3 条标准目录/)).toBeInTheDocument();
    expect(screen.getByText('GB/T 39786-2021')).toBeInTheDocument();
    expect(screen.getByText('信息安全技术 信息系统密码应用基本要求')).toBeInTheDocument();
    expect(screen.getByText('被替代')).toBeInTheDocument();
    expect(screen.getAllByRole('link', { name: '官方来源' })[0]).toHaveAttribute(
      'href',
      'https://example.test/GB/T 39786-2021',
    );

    fireEvent.click(screen.getByRole('button', { name: '生成控制项证据映射' }));
    expect(await screen.findByText('app.user_auth')).toBeInTheDocument();
    expect(screen.getAllByText('已观察到证据').length).toBeGreaterThan(0);
    expect(screen.getAllByText('需人工复核').length).toBeGreaterThan(0);
    expect(screen.getByText('不可评估')).toBeInTheDocument();
    expect(screen.getAllByText(/SM2 签名资产/).length).toBeGreaterThan(0);
    expect(screen.getByText(/直接 · SM2 签名资产 · C2/)).toBeInTheDocument();
    expect(screen.getByText('原因：缺少发布链或运行时校验证据')).toBeInTheDocument();
    expect(screen.getByText(/项目资产 1 个；证书 未提供；TLCP 未提供/)).toBeInTheDocument();
    expect(screen.getAllByText(/不等于控制项未实施/).length).toBeGreaterThan(0);
    expect(screen.getByText(/不是 GB\/T 43206-2023 或密评结论/)).toBeInTheDocument();

    const post = calls.find((call) => call.url.includes('/assessments/guomi-evidence'));
    expect(post?.method).toBe('POST');
    expect(post?.body).toBeNull();

    fireEvent.change(screen.getByLabelText('国密证据评估级别'), { target: { value: '4' } });
    await waitFor(() => {
      expect(screen.queryByText('app.user_auth')).not.toBeInTheDocument();
    });
    fireEvent.click(screen.getByRole('button', { name: '生成控制项证据映射' }));
    await waitFor(() => {
      expect(screen.getByText('app.user_auth')).toBeInTheDocument();
    });
    expect(calls.some((call) => call.url.includes('/assessments/guomi-evidence?level=4'))).toBe(
      true,
    );
  });

  it('flags a snapshot change between assessment pages and recovers on reload', async () => {
    const item: GuomiAssessment = {
      assessment_id: 'gma_demo',
      asset_id: 'ast_demo',
      profile: 'guomi',
      status: 'evaluated',
      rule_pack_id: 'cryptaloom.guomi',
      rule_pack_version: '1.0.0',
      context: {
        deployment_protocol: null,
        target_runtime: null,
        key_management_constraints: [],
        data_format_constraints: [],
      },
      context_digest: 'ctx',
      exposure: 'not_guomi_target',
      verdict: 'not_applicable',
      compliance_claimed: false,
      sm2_role: null,
      rationale: [],
      candidates: [],
      impacted_components: [],
      unknowns: [],
      manual_review: [],
      limitations: [],
      rule: { rule_id: 'guomi.na', rule_version: 1, rationale: '测试夹具', references: [] },
    };
    const page = (digest: string): GuomiProjectAssessment => ({
      project_id: PROJECT.project_id,
      profile: 'guomi',
      status: 'evaluated',
      compliance_claimed: false,
      rule_pack_id: 'cryptaloom.guomi',
      rule_pack_version: '1.0.0',
      context: item.context,
      context_digest: 'ctx',
      snapshot_digest: digest,
      total: 51,
      items: [item],
      returned: 1,
      limit: 50,
      offset: 0,
      verdict_counts: { not_applicable: 51 },
      exposure_counts: { not_guomi_target: 51 },
      limitation: '测试夹具',
    });
    vi.spyOn(api.projects, 'list').mockResolvedValue([PROJECT]);
    vi.spyOn(api.standards, 'guomi').mockResolvedValue(CATALOG);
    const assess = vi.spyOn(api.projects, 'assessGuomi').mockResolvedValue(page('a'.repeat(64)));

    render(<Guomi />);
    fireEvent.click(await screen.findByRole('button', { name: '运行评估' }));
    await screen.findByText('ast_demo');
    expect(screen.queryByText(/翻页期间资产快照发生变化/)).not.toBeInTheDocument();

    assess.mockResolvedValue(page('b'.repeat(64)));
    fireEvent.click(screen.getByRole('button', { name: '下一页' }));
    expect(await screen.findByText(/翻页期间资产快照发生变化/)).toBeInTheDocument();

    assess.mockResolvedValue(page('a'.repeat(64)));
    fireEvent.click(screen.getByRole('button', { name: '重新加载第一页' }));
    await waitFor(() =>
      expect(screen.queryByText(/翻页期间资产快照发生变化/)).not.toBeInTheDocument(),
    );
  });
});
