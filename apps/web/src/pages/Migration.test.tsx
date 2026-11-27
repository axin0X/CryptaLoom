import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { Migration } from './Migration';
import type {
  AssessmentDifference,
  BlockerClosure,
  CryptoAsset,
  DecisionUpdateResponse,
  DualProjectAssessmentPage,
  GuomiAssessment,
  MigrationPlan,
  MigrationPlanPage,
  MigrationPlanView,
  PlanDecision,
  PlanSummary,
  PlanTask,
  PQCAssessment,
  Project,
  TaskBlocker,
  TaskDecisionState,
  TaskStatus,
} from '../types';

const PROJECT: Project = {
  project_id: 'prj_migration',
  name: 'migration-demo',
  root_path: 'C:/work/migration-demo',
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

const ASSET: CryptoAsset = {
  asset_id: 'ast_0123456789abcdef01234567',
  project_id: PROJECT.project_id,
  algorithm_id: 'alg.rsa',
  usage_type: 'digital_signature',
  operation: 'sign',
  parameters: { key_size: 2048 },
  component_id: 'component:service',
  library_id: 'library:cryptography',
  protocol_id: 'protocol:tls13',
  source_locations: [{ path: 'app.py', line_start: 12, line_end: 12 }],
  confidence_level: 'C2',
  finding_status: 'confirmed_static',
  review_status: 'unreviewed',
  first_seen_scan_id: 'scn_1',
  last_seen_scan_id: 'scn_1',
  finding_count: 1,
  unknown_fields: [],
  limitations: [],
  is_current: true,
};

const PQC: PQCAssessment = {
  assessment_id: 'pqc_1',
  asset_id: ASSET.asset_id,
  profile: 'pqc',
  status: 'evaluated',
  rule_pack_id: 'cryptaloom.pqc.policy',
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
  context_scope: 'default',
  exposure: 'quantum_vulnerable',
  verdict: 'migration_recommended',
  migration_status: 'not_started',
  current_compromise_asserted: false,
  rationale: ['RSA 签名面临量子威胁'],
  risk_factors: [{ factor_id: 'quantum', description: '量子计算' }],
  candidates: [
    {
      algorithm_id: 'ml-dsa',
      parameter_sets: ['ML-DSA-65'],
      rationale: '标准化签名候选',
      preconditions: ['协议支持'],
      impact_scope: ['接口：签名 API'],
      tradeoffs: ['签名更长'],
      constraint_checks: [],
      requires_manual_decision: true,
      references: [],
    },
  ],
  impacted_components: ['component:service', 'protocol:tls13'],
  unknowns: ['协议是否支持 PQC'],
  manual_review: ['确认协议 profile'],
  limitations: ['静态证据'],
  rule: {
    rule_id: 'pqc.signature.rsa',
    rule_version: 1,
    rationale: 'RSA 签名迁移',
    references: [],
  },
};

const GUOMI: GuomiAssessment = {
  assessment_id: 'guomi_1',
  asset_id: ASSET.asset_id,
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
  context_digest: 'sha256:guomi',
  context_scope: 'default',
  exposure: 'traditional_algorithm',
  verdict: 'guomi_candidate',
  compliance_claimed: false,
  sm2_role: 'signature',
  rationale: ['可用 SM2 签名'],
  candidates: [
    {
      algorithm_id: 'sm2',
      name: 'SM2',
      role: 'signature',
      parameter_sets: ['sm2p256v1'],
      rationale: '国密签名候选',
      preconditions: ['证书支持'],
      impacts: [{ scope: 'certificate', description: '证书链需要 SM2' }],
      tradeoffs: ['生态限制'],
      constraint_checks: [],
      requires_manual_decision: true,
      references: [],
    },
  ],
  impacted_components: ['component:service', 'protocol:tlcp'],
  unknowns: ['TLCP 配置未知'],
  manual_review: ['确认证书链'],
  limitations: ['静态证据'],
  rule: {
    rule_id: 'guomi.signature.rsa',
    rule_version: 1,
    rationale: '传统签名可评估国密候选',
    references: [],
  },
};

const DIFFERENCES: AssessmentDifference[] = [
  {
    dimension: 'candidate',
    pqc_summary: ['ML-DSA'],
    guomi_summary: ['SM2'],
    shared: [],
    difference: 'ML-DSA vs SM2',
  },
  {
    dimension: 'interface',
    pqc_summary: ['签名 API'],
    guomi_summary: ['签名 API'],
    shared: [],
    difference: '签名 API 相同，调用契约仍需确认',
  },
  {
    dimension: 'certificate',
    pqc_summary: ['PQC 证书'],
    guomi_summary: ['SM2 证书链'],
    shared: [],
    difference: '证书链不同',
  },
  {
    dimension: 'protocol',
    pqc_summary: ['TLS 1.3'],
    guomi_summary: ['TLCP'],
    shared: [],
    difference: '协议 profile 不同',
  },
  {
    dimension: 'key_management',
    pqc_summary: ['未知'],
    guomi_summary: ['HSM 需求'],
    shared: [],
    difference: '密钥管理约束不同',
  },
  {
    dimension: 'data_format',
    pqc_summary: ['更长签名'],
    guomi_summary: ['DER'],
    shared: [],
    difference: '数据格式不同',
  },
  {
    dimension: 'deployment',
    pqc_summary: ['未提供'],
    guomi_summary: ['未提供'],
    shared: [],
    difference: '部署上下文均未提供',
  },
];

const ASSESSMENT: DualProjectAssessmentPage = {
  project_id: PROJECT.project_id,
  profile: 'pqc+guomi',
  status: 'evaluated',
  pqc_rule_pack_id: 'cryptaloom.pqc.policy',
  pqc_rule_pack_version: '1.0.0',
  guomi_rule_pack_id: 'cryptaloom.guomi.policy',
  guomi_rule_pack_version: '1.0.0',
  pqc_context_scope: 'default',
  guomi_context_scope: 'default',
  total: 1,
  returned: 1,
  limit: 50,
  offset: 0,
  items: [
    {
      dual_id: 'dual_1',
      asset_id: ASSET.asset_id,
      asset: ASSET,
      profile: 'pqc+guomi',
      pqc: PQC,
      guomi: GUOMI,
      comparison: {
        comparison_id: 'cmp_1',
        asset_id: ASSET.asset_id,
        profile: 'pqc+guomi',
        outcome: 'alternative',
        options: [
          {
            target: 'pqc',
            assessment_id: PQC.assessment_id,
            verdict: PQC.verdict,
            exposure: PQC.exposure,
            candidates: [{ algorithm_id: 'ml-dsa', parameter_sets: ['ML-DSA-65'], role: null }],
            unknowns: PQC.unknowns,
          },
          {
            target: 'guomi',
            assessment_id: GUOMI.assessment_id,
            verdict: GUOMI.verdict,
            exposure: GUOMI.exposure,
            candidates: [{ algorithm_id: 'sm2', parameter_sets: ['sm2p256v1'], role: 'signature' }],
            unknowns: GUOMI.unknowns,
          },
        ],
        differences: DIFFERENCES,
        shared_prerequisites: [
          {
            prerequisite_id: 'prereq_1',
            description: '确认服务身份绑定',
            dimensions: ['protocol'],
            pqc_rule_ids: ['pqc.signature.rsa'],
            guomi_rule_ids: ['guomi.signature.rsa'],
          },
        ],
        conflicts: [
          {
            conflict_id: 'conf_1',
            kind: 'exclusive_candidates',
            severity: 'review',
            description: '候选互斥，需人工选择',
            pqc_rule_ids: [],
            guomi_rule_ids: [],
            resolution: '评审后选择路径',
          },
        ],
        unknowns: ['两侧上下文不完整'],
        mixed_schemes: [
          {
            scheme_id: 'mixed.parallel_signatures',
            pattern: 'parallel_signatures',
            asset_id: ASSET.asset_id,
            status: 'review_required',
            pqc_algorithm_ids: ['ml-dsa'],
            guomi_algorithm_ids: ['sm2'],
            protocol_basis: [
              { identifier: 'FIPS 204', title: 'ML-DSA', version: '2024', url: null },
            ],
            required_security_evidence: ['双签名组合安全证明'],
            protocol_requirements: ['定义双签名顺序和失败关闭'],
            limitations: ['双签名不是联合安全证明'],
            automatic_activation: false,
            safe_to_enable: false,
          },
        ],
        requires_manual_decision: true,
        rationale: ['两套候选并列'],
        limitations: ['不改变任一 verdict'],
      },
      limitations: ['并列保留'],
    },
  ],
  outcome_counts: { alternative: 1 },
  conflict_counts: { review: 1 },
  mixed_scheme_count: 1,
  compliance_claimed: false,
  limitation: '比较不合并 verdict',
};

const SUMMARY: PlanSummary = {
  assets_total: 1,
  comparable_assets: 1,
  actionable_assets: 1,
  tasks_total: 3,
  tasks_by_target: { pqc: 1, guomi: 1, shared: 0 },
  tasks_by_phase: { review: 1, design: 1, handoff: 1 },
  conflicts_blocking: 0,
  conflicts_review: 1,
  unknown_assets: 1,
  mixed_schemes: 1,
  impact_components: 3,
  decisions_accepted: 0,
  decisions_rejected: 0,
};

function makeTask(
  taskId: string,
  target: PlanTask['target'],
  kind: PlanTask['kind'],
  phase: PlanTask['phase'],
  dependsOn: string[] = [],
): PlanTask {
  return {
    task_id: taskId,
    plan_version: 1,
    asset_id: ASSET.asset_id,
    target,
    phase,
    kind,
    title: `${target} ${kind}`,
    description: '只生成评审与交接任务，不自动改码或改配置。',
    source: {
      asset_id: ASSET.asset_id,
      algorithm_id: ASSET.algorithm_id,
      usage_type: ASSET.usage_type,
      component_id: ASSET.component_id ?? null,
      library_id: ASSET.library_id ?? null,
      protocol_id: ASSET.protocol_id ?? null,
      traces: [
        {
          profile: target === 'guomi' ? 'guomi' : 'pqc',
          assessment_id: target === 'guomi' ? GUOMI.assessment_id : PQC.assessment_id,
          rule_id: target === 'guomi' ? 'guomi.signature.rsa' : 'pqc.signature.rsa',
          rule_version: 1,
          rule_pack_id: 'pack',
          rule_pack_version: '1.0.0',
          candidate_ids: [],
        },
      ],
      impacted_components: ['component:service', 'protocol:tls13'],
    },
    depends_on: dependsOn,
    blockers:
      target === 'pqc'
        ? [
            {
              blocker_id: 'block_1',
              kind: 'manual_decision',
              description: '等待人工决策',
              rule_ids: [],
              required_evidence: [],
            },
          ]
        : [],
    requires_manual_decision: true,
  };
}

const TASKS = [
  makeTask('task_pqc_review', 'pqc', 'candidate_review', 'review'),
  makeTask('task_guomi_design', 'guomi', 'design', 'design', ['task_pqc_review']),
  makeTask('task_handoff', 'pqc', 'handoff', 'handoff', ['task_guomi_design']),
];

function makeStates(decisions: MigrationPlanPage['decisions'] = []): TaskDecisionState[] {
  const decisionsByTask = new Map(decisions.map((decision) => [decision.task_id, decision]));
  return TASKS.map((task) => {
    const selected = decisionsByTask.get(task.task_id);
    let effectiveStatus: TaskStatus = 'not_started';
    if (selected) effectiveStatus = 'not_started';
    else if (task.task_id === TASKS[0]?.task_id) effectiveStatus = 'blocked';
    return {
      task_id: task.task_id,
      decision: selected ?? null,
      effective_status: effectiveStatus,
      unmet_dependencies: task.depends_on,
      rejected_ancestors: [],
      active_blockers: task.blockers,
      resolved_blockers: [],
      blocker_closures: [],
    };
  });
}

function makePage(decisions: MigrationPlanPage['decisions'] = []): MigrationPlanPage {
  return {
    plan_id: 'mplan_demo',
    project_id: PROJECT.project_id,
    plan_version: 1,
    profile: 'pqc+guomi',
    plan_status: 'blocked_by_evidence',
    generated_at: '2026-11-21T10:00:00+00:00',
    input_digest: 'sha256:plan',
    migration_rule_pack_id: 'cryptaloom.migration.dual_target',
    migration_rule_pack_version: '1.0.0',
    pqc_rule_pack_id: 'cryptaloom.pqc.policy',
    pqc_rule_pack_version: '1.0.0',
    guomi_rule_pack_id: 'cryptaloom.guomi.policy',
    guomi_rule_pack_version: '1.0.0',
    pqc_context_scope: 'default',
    guomi_context_scope: 'default',
    summary: {
      ...SUMMARY,
      decisions_accepted: decisions.filter((item) => item.decision === 'accepted').length,
      decisions_rejected: decisions.filter((item) => item.decision === 'rejected').length,
    },
    total: 3,
    returned: 3,
    limit: 50,
    offset: 0,
    items: TASKS,
    task_states: makeStates(decisions),
    decisions,
    blockers_open: 1,
    blockers_closed: 0,
    limitations: ['不自动改码或改配置'],
  };
}

function makeView(decisions: MigrationPlanPage['decisions'] = []): MigrationPlanView {
  const page = makePage(decisions);
  const plan: MigrationPlan = {
    plan_id: page.plan_id,
    project_id: page.project_id,
    plan_version: 1,
    profile: page.profile,
    status: 'needs_decision',
    migration_rule_pack_id: page.migration_rule_pack_id,
    migration_rule_pack_version: page.migration_rule_pack_version,
    pqc_context_scope: page.pqc_context_scope,
    guomi_context_scope: page.guomi_context_scope,
    generated_at: page.generated_at,
    input_digest: page.input_digest,
    assessment: ASSESSMENT,
    tasks: page.items,
    edges: [
      {
        edge_id: 'edge_1',
        source_task_id: 'task_pqc_review',
        target_task_id: 'task_guomi_design',
        relation: 'depends_on',
      },
      {
        edge_id: 'edge_2',
        source_task_id: 'task_guomi_design',
        target_task_id: 'task_handoff',
        relation: 'depends_on',
      },
    ],
    topological_order: ['task_pqc_review', 'task_guomi_design', 'task_handoff'],
    impact_graph: {
      nodes: [
        {
          node_id: 'imp_asset',
          kind: 'asset',
          label: 'alg.rsa',
          asset_id: ASSET.asset_id,
          task_id: null,
          target: null,
        },
        {
          node_id: 'imp_component',
          kind: 'component',
          label: 'service',
          asset_id: ASSET.asset_id,
          task_id: null,
          target: null,
        },
        {
          node_id: 'imp_task',
          kind: 'task',
          label: 'pqc candidate_review',
          asset_id: ASSET.asset_id,
          task_id: 'task_pqc_review',
          target: 'pqc',
        },
      ],
      edges: [
        {
          edge_id: 'imp_edge_1',
          source_id: 'imp_asset',
          target_id: 'imp_component',
          relation: 'affects',
        },
        {
          edge_id: 'imp_edge_2',
          source_id: 'imp_asset',
          target_id: 'imp_task',
          relation: 'has_task',
        },
      ],
      truncated: false,
      asset_count: 1,
      component_count: 1,
      limitation: '线索不等于实际调用',
    },
    summary: page.summary,
    limitations: page.limitations,
    decisions,
  };
  return {
    plan,
    plan_status: page.plan_status,
    task_states: page.task_states,
    decisions,
  };
}

function makeLargePlan(count: number): {
  tasks: PlanTask[];
  page: MigrationPlanPage;
  view: MigrationPlanView;
} {
  const tasks = Array.from({ length: count }, (_, index) =>
    makeTask(
      `task_page_${String(index).padStart(3, '0')}`,
      index % 2 ? 'guomi' : 'pqc',
      'candidate_review',
      'review',
    ),
  );
  const base = makePage();
  const states: TaskDecisionState[] = tasks.map((task, index) => ({
    task_id: task.task_id,
    decision: null,
    effective_status: index === 53 ? 'done' : 'not_started',
    unmet_dependencies: task.depends_on,
    rejected_ancestors: [],
    active_blockers: task.blockers,
    resolved_blockers: [],
    blocker_closures: [],
  }));
  const pqcCount = tasks.filter((task) => task.target === 'pqc').length;
  const guomiCount = tasks.filter((task) => task.target === 'guomi').length;
  const page: MigrationPlanPage = {
    ...base,
    total: count,
    returned: count,
    items: tasks,
    task_states: states,
    summary: {
      ...base.summary,
      tasks_total: count,
      tasks_by_target: { pqc: pqcCount, guomi: guomiCount, shared: 0 },
      decisions_accepted: 0,
      decisions_rejected: 0,
    },
    blockers_open: 0,
  };
  const view = makeView();
  return {
    tasks,
    page,
    view: { ...view, plan: { ...view.plan, tasks, summary: page.summary }, task_states: states },
  };
}

function response(body: unknown, status = 200) {
  return {
    ok: status < 400,
    status,
    statusText: status === 200 ? 'OK' : 'Error',
    json: () => Promise.resolve(body),
  } as unknown as Response;
}

let currentDecisions: MigrationPlanPage['decisions'] = [];

function installFetch(): void {
  const fetchMock = vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
    const url = typeof input === 'string' ? input : input instanceof URL ? input.href : input.url;
    const method = init?.method ?? 'GET';
    if (url.endsWith('/api/projects')) return Promise.resolve(response([PROJECT]));
    if (url.match(/\/api\/projects\/prj_migration\/migration-plans(\?|$)/)) {
      if (method === 'POST') return Promise.resolve(response(makePage(currentDecisions)));
      return Promise.resolve(response([]));
    }
    if (url.match(/\/api\/projects\/prj_migration\/migration-plans\/1\/snapshot$/)) {
      return Promise.resolve(response(makeView(currentDecisions)));
    }
    if (url.match(/\/api\/projects\/prj_migration\/migration-plans\/1(\?|$)/)) {
      return Promise.resolve(response(makePage(currentDecisions)));
    }
    if (url.endsWith('/api/projects/prj_migration/assessments/combined?limit=50&offset=0')) {
      return Promise.resolve(response(ASSESSMENT));
    }
    if (url.endsWith('/migration-plans/1/decisions/batch')) {
      const rawBody = init?.body;
      if (typeof rawBody !== 'string') throw new Error('expected a JSON string body');
      const requestBody = JSON.parse(rawBody) as {
        task_ids: string[];
        decision: 'accepted' | 'rejected';
        reason: string;
        owner: string;
        status: 'not_started' | 'blocked' | 'in_progress' | 'done' | 'not_applicable';
      };
      expect(requestBody.task_ids).toHaveLength(3);
      currentDecisions = requestBody.task_ids.map((taskId, index) => ({
        decision_id: `dec_batch_${String(index)}`,
        project_id: PROJECT.project_id,
        plan_id: 'mplan_demo',
        plan_version: 1,
        task_id: taskId,
        decision: requestBody.decision,
        reason: requestBody.reason,
        owner: requestBody.owner,
        status: requestBody.status,
        decided_at: '2026-11-21T12:00:00+00:00',
        updated_at: '2026-11-21T12:00:00+00:00',
      }));
      return Promise.resolve(
        response({
          applied: requestBody.task_ids.length,
          decisions_total: currentDecisions.length,
          plan_status: 'decision_in_progress',
        }),
      );
    }
    if (url.endsWith('/tasks/task_pqc_review/decision')) {
      const rawBody = init?.body;
      if (typeof rawBody !== 'string') throw new Error('expected a JSON string body');
      const requestBody = JSON.parse(rawBody) as {
        decision: 'accepted' | 'rejected';
        reason: string;
        owner: string;
        status: 'not_started' | 'blocked' | 'in_progress' | 'done' | 'not_applicable';
      };
      const decision: PlanDecision = {
        decision_id: 'dec_1',
        project_id: PROJECT.project_id,
        plan_id: 'mplan_demo',
        plan_version: 1,
        task_id: 'task_pqc_review',
        decision: requestBody.decision,
        reason: requestBody.reason,
        owner: requestBody.owner,
        status: requestBody.status,
        decided_at: '2026-11-21T11:00:00+00:00',
        updated_at: '2026-11-21T11:00:00+00:00',
      };
      currentDecisions = [decision];
      const taskState = makeStates(currentDecisions).find(
        (item) => item.task_id === decision.task_id,
      );
      if (!taskState) throw new Error('missing task state');
      const result: DecisionUpdateResponse = {
        decision,
        task_state: taskState,
        plan_status: 'decision_in_progress',
      };
      return Promise.resolve(response(result));
    }
    return Promise.reject(new Error(`unexpected request: ${method} ${url}`));
  });
  vi.stubGlobal('fetch', fetchMock);
}

beforeEach(() => {
  window.location.hash = '#/migration';
  currentDecisions = [];
  installFetch();
});

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe('Migration', () => {
  it('renders independent PQC and Guomi conclusions with explicit mixed-scheme limits', async () => {
    render(<Migration />);

    expect(await screen.findByText('migration-demo')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: '运行双目标比较' }));

    expect(await screen.findByText('并列评估资产')).toBeInTheDocument();
    expect(screen.getByText('migration_recommended')).toBeInTheDocument();
    expect(screen.getByText('guomi_candidate')).toBeInTheDocument();
    expect(screen.getByText('七个差异维度')).toBeInTheDocument();
    expect(screen.getByText(/双签名不是联合安全证明/)).toBeInTheDocument();
    expect(screen.getByText(/review_required/)).toBeInTheDocument();
    expect(screen.getByText(/禁止自动启用/)).toBeInTheDocument();
    expect(screen.getByText(/比较不合并 verdict/)).toBeInTheDocument();
  });

  it('generates a plan, shows traceable tasks, and records a human decision', async () => {
    render(<Migration />);

    await screen.findByText('migration-demo');
    fireEvent.click(screen.getByRole('button', { name: '生成迁移计划' }));

    expect(await screen.findByText('计划状态')).toBeInTheDocument();
    expect(screen.getByText('证据不足阻塞')).toBeInTheDocument();
    expect(screen.getAllByText('pqc candidate_review').length).toBeGreaterThan(0);
    expect(screen.getAllByText(/规则 pqc.signature.rsa/).length).toBeGreaterThan(0);
    expect(screen.getByText('影响范围图')).toBeInTheDocument();
    expect(screen.getByRole('img', { name: '迁移影响范围图' })).toBeInTheDocument();

    const decisionButton = screen.getAllByRole('button', { name: '决策 / 证据' })[0];
    if (!decisionButton) throw new Error('missing decision button');
    fireEvent.click(decisionButton);
    fireEvent.change(screen.getByLabelText('决策负责人'), { target: { value: 'alice' } });
    fireEvent.change(screen.getByLabelText('决策理由'), {
      target: { value: '确认候选评审路径' },
    });
    fireEvent.click(screen.getByRole('button', { name: '保存决策' }));

    await waitFor(() => {
      expect(screen.getByText(/已记录：accepted/)).toBeInTheDocument();
    });
    expect(screen.getAllByText(/alice/).length).toBeGreaterThan(0);
    expect(screen.getByText('JSON 报告')).toHaveAttribute(
      'href',
      '/api/projects/prj_migration/migration-plans/1/report?format=json',
    );
  });

  it('records a human evidence closure and reopens it', async () => {
    const blocker: TaskBlocker = {
      blocker_id: 'block_unknown',
      kind: 'unknown_fact',
      description: '部署协议未确认',
      rule_ids: [],
      required_evidence: ['说明部署协议来源'],
    };
    const closure: BlockerClosure = {
      closure_id: 'bclose_demo',
      project_id: PROJECT.project_id,
      plan_id: 'mplan_demo',
      plan_version: 1,
      task_id: 'task_guomi_design',
      blocker_id: blocker.blocker_id,
      resolved_by: 'manual',
      run_id: null,
      run_digest: null,
      run_status: null,
      note: '已核对部署文档，协议为 TLS 1.3',
      owner: 'alice',
      created_at: '2026-11-21T11:30:00+00:00',
      updated_at: '2026-11-21T11:30:00+00:00',
    };
    const basePage = makePage();
    const openState: TaskDecisionState = {
      ...basePage.task_states[1]!,
      active_blockers: [blocker],
    };
    const closedState: TaskDecisionState = {
      ...openState,
      active_blockers: [],
      resolved_blockers: [blocker],
      blocker_closures: [closure],
    };
    const openPage: MigrationPlanPage = {
      ...basePage,
      task_states: basePage.task_states.map((state) =>
        state.task_id === openState.task_id ? openState : state,
      ),
      blockers_open: 1,
      blockers_closed: 0,
    };
    const closedPage: MigrationPlanPage = {
      ...openPage,
      task_states: openPage.task_states.map((state) =>
        state.task_id === closedState.task_id ? closedState : state,
      ),
      blockers_open: 0,
      blockers_closed: 1,
    };
    let page = openPage;

    const fetchMock = vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
      const url = typeof input === 'string' ? input : input instanceof URL ? input.href : input.url;
      const method = init?.method ?? 'GET';
      if (url.endsWith('/api/projects')) return Promise.resolve(response([PROJECT]));
      if (url.match(/\/migration-plans(\?|$)/)) {
        if (method === 'POST') return Promise.resolve(response(page));
        return Promise.resolve(response([]));
      }
      if (url.match(/\/migration-plans\/1\/snapshot$/)) {
        return Promise.resolve(response(makeView()));
      }
      if (url.match(/\/migration-plans\/1(\?|$)/)) {
        return Promise.resolve(response(page));
      }
      if (url.endsWith('/api/projects/prj_migration/assessments/combined?limit=50&offset=0')) {
        return Promise.resolve(response(ASSESSMENT));
      }
      if (url.includes('/blockers/block_unknown/close')) {
        if (method === 'DELETE') {
          page = openPage;
          return Promise.resolve(
            response({
              closure: null,
              task_state: openState,
              plan_status: 'blocked_by_evidence',
            }),
          );
        }
        if (typeof init?.body !== 'string') throw new Error('expected a JSON body');
        const body = JSON.parse(init.body) as { resolved_by: string; note: string; owner: string };
        expect(body).toMatchObject({
          resolved_by: 'manual',
          note: '已核对部署文档，协议为 TLS 1.3',
          owner: 'alice',
        });
        page = closedPage;
        return Promise.resolve(
          response({
            closure,
            task_state: closedState,
            plan_status: 'decision_in_progress',
          }),
        );
      }
      return Promise.reject(new Error(`unexpected request: ${method} ${url}`));
    });
    vi.stubGlobal('fetch', fetchMock);

    render(<Migration />);
    await screen.findByText('migration-demo');
    fireEvent.click(screen.getByRole('button', { name: '生成迁移计划' }));
    await screen.findByText('计划状态');
    fireEvent.click(screen.getAllByRole('button', { name: '决策 / 证据' })[1]!);

    expect(screen.getByText(/证据阻塞（1 未解除/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: '解除此证据' }));
    fireEvent.change(screen.getByLabelText('人工声明'), {
      target: { value: '已核对部署文档，协议为 TLS 1.3' },
    });
    fireEvent.change(screen.getByLabelText('证据解除人'), { target: { value: 'alice' } });
    fireEvent.click(screen.getByRole('button', { name: '提交解除' }));

    await waitFor(() => {
      expect(screen.getByText(/已解除「未知事实」：人工声明/)).toBeInTheDocument();
    });
    expect(screen.getByText(/证据阻塞（0 未解除 \/ 1 已解除）/)).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: '撤销解除' }));
    await waitFor(() => {
      expect(screen.getByText('已撤销解除，该证据重新计为未解除。')).toBeInTheDocument();
    });
    expect(screen.getByText(/证据阻塞（1 未解除/)).toBeInTheDocument();
  });

  it('applies one decision to every plan task from the batch panel', async () => {
    render(<Migration />);
    await screen.findByText('migration-demo');
    fireEvent.click(screen.getByRole('button', { name: '生成迁移计划' }));
    expect(await screen.findByText('计划状态')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: '批量决策' }));
    fireEvent.change(screen.getByLabelText('批量决策负责人'), { target: { value: 'alice' } });
    fireEvent.change(screen.getByLabelText('批量决策理由'), {
      target: { value: '批量接受评审' },
    });
    const batchButton = screen.getByRole('button', { name: '批量写入 3 条' });
    expect(batchButton).toBeDisabled();
    fireEvent.click(screen.getByRole('checkbox'));
    fireEvent.click(batchButton);

    await waitFor(() => {
      expect(screen.getByText(/已批量记录 3 条/)).toBeInTheDocument();
    });
    expect(
      screen.getByText(/已批量记录 3 条（累计 3 条决策）：接受 \/ 未开始/),
    ).toBeInTheDocument();
  });

  it('pages the full task snapshot and keeps batch scope aligned with filters', async () => {
    const { tasks, page, view } = makeLargePlan(55);
    const batchIds: string[] = [];
    const fetchMock = vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
      const url = typeof input === 'string' ? input : input instanceof URL ? input.href : input.url;
      const method = init?.method ?? 'GET';
      if (url.endsWith('/api/projects')) return Promise.resolve(response([PROJECT]));
      if (url.endsWith('/migration-plans/1/decisions/batch')) {
        if (typeof init?.body !== 'string') throw new Error('expected a JSON string body');
        const body = JSON.parse(init.body) as { task_ids: string[] };
        batchIds.push(...body.task_ids);
        return Promise.resolve(
          response({
            applied: body.task_ids.length,
            decisions_total: body.task_ids.length,
            plan_status: 'decision_in_progress',
          }),
        );
      }
      if (url.endsWith('/migration-plans/1/snapshot')) return Promise.resolve(response(view));
      if (url.match(/\/migration-plans\/1(\?|$)/)) return Promise.resolve(response(page));
      if (url.match(/\/migration-plans(\?|$)/)) {
        return Promise.resolve(response(method === 'POST' ? page : []));
      }
      return Promise.reject(new Error(`unexpected request: ${method} ${url}`));
    });
    vi.stubGlobal('fetch', fetchMock);

    render(<Migration />);
    await screen.findByText('migration-demo');
    fireEvent.click(screen.getByRole('button', { name: '生成迁移计划' }));
    expect(await screen.findByText('计划状态')).toBeInTheDocument();

    expect(screen.getByText(/第 1 \/ 2 页 · 共 55 个任务/)).toBeInTheDocument();
    expect(screen.getAllByRole('row')).toHaveLength(51);

    fireEvent.click(screen.getByRole('button', { name: '下一页' }));
    expect(screen.getByText(/第 2 \/ 2 页 · 共 55 个任务/)).toBeInTheDocument();
    expect(screen.getAllByRole('row')).toHaveLength(6);
    fireEvent.click(screen.getByRole('button', { name: '上一页' }));

    fireEvent.change(screen.getByLabelText('任务目标筛选'), { target: { value: 'guomi' } });
    expect(screen.getByText(/第 1 \/ 1 页 · 筛选后 27 \/ 共 55 个任务/)).toBeInTheDocument();
    expect(screen.getAllByRole('row')).toHaveLength(28);
    expect(screen.getByText('已完成')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: '批量决策' }));
    expect(screen.getByText(/范围：上方筛选后的 27 条（共 55 个任务）/)).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText('批量决策负责人'), { target: { value: 'alice' } });
    fireEvent.change(screen.getByLabelText('批量决策理由'), {
      target: { value: '只接受国密任务' },
    });
    fireEvent.click(screen.getByRole('checkbox'));
    fireEvent.click(screen.getByRole('button', { name: '批量写入 27 条' }));

    await waitFor(() => {
      expect(screen.getByText(/已批量记录 27 条/)).toBeInTheDocument();
    });
    const guomiTaskIds = tasks
      .filter((task) => task.target === 'guomi')
      .map((task) => task.task_id);
    expect(batchIds).toHaveLength(27);
    expect(new Set(batchIds).size).toBe(27);
    expect([...batchIds].sort()).toEqual([...guomiTaskIds].sort());
  });

  it('keeps the plan page usable when the default assessment has no project yet', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(() => Promise.reject(new Error('offline'))),
    );
    render(<Migration />);
    expect(await screen.findByText(/offline/)).toBeInTheDocument();
    expect(screen.getByText(/双目标迁移计划/)).toBeInTheDocument();
    expect(screen.getByText(/不合并 verdict/)).toBeInTheDocument();
  });
});
