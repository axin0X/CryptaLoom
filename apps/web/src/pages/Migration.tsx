import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { api } from '../api';
import { EmptyBlock, ErrorBlock, LoadingBlock } from '../components/StateBlock';
import { useAsync } from '../hooks/useAsync';
import { useOptionalProjectScope } from '../project-scope-context';
import type {
  AssetComparison,
  BlockerClosure,
  BlockerResolvedBy,
  DecisionOutcome,
  DualAssetAssessment,
  DualAssessmentRequest,
  DualProjectAssessmentPage,
  ImpactGraph,
  MigrationPlanPage,
  MigrationPlanView,
  PlanTask,
  PolicyProfile,
  TaskBlocker,
  TaskDecisionState,
  TaskStatus,
  ValidationRunRecord,
} from '../types';

const PAGE_SIZE = 50;
const IMPACT_NODE_LIMIT = 120;

const OUTCOME_LABELS: Record<string, string> = {
  complementary: '互补路径',
  alternative: '备选路径',
  hybrid_review: '混合方案评审',
  single_target: '单目标',
  already_multi_target: '已满足双目标',
  no_action: '无需动作',
  unknown: '未知',
};

const DIMENSION_LABELS: Record<string, string> = {
  candidate: '候选方案',
  interface: '接口变化',
  certificate: '证书依赖',
  protocol: '协议依赖',
  key_management: '密钥管理',
  data_format: '数据格式',
  deployment: '部署上下文',
};

const TARGET_LABELS: Record<string, string> = {
  pqc: 'PQC',
  guomi: '国密',
  shared: '共同',
};

const PHASE_LABELS: Record<string, string> = {
  context: '上下文',
  review: '评审',
  design: '设计',
  handoff: '交接',
};

const KIND_LABELS: Record<string, string> = {
  shared_prerequisite: '共同前置',
  candidate_review: '候选评审',
  conflict_gate: '冲突闸门',
  protocol_proof: '协议证明',
  design: '方案设计',
  handoff: '人工交接',
  combined_review: '联合评审',
};

const STATUS_LABELS: Record<string, string> = {
  not_started: '未开始',
  blocked: '阻塞',
  in_progress: '进行中',
  done: '已完成',
  not_applicable: '不适用',
};

const PLAN_STATUS_LABELS: Record<string, string> = {
  needs_decision: '待人工决策',
  decision_in_progress: '决策记录中',
  decisions_recorded: '决策已记录',
  blocked_by_evidence: '证据不足阻塞',
};

const CONFLICT_KIND_LABELS: Record<string, string> = {
  exclusive_candidates: '候选互斥',
  hybrid_proof_required: '混合方案需证明',
  dual_certificate_chain: '双证书链',
  deployment_protocol_mismatch: '部署协议不一致',
  unknown_context: '上下文未知',
};

const BLOCKER_KIND_LABELS: Record<string, string> = {
  unknown_fact: '未知事实',
  conflict: '冲突',
  protocol_proof: '协议证明',
  manual_decision: '人工决策',
};

const EVIDENCE_SOURCE_LABELS: Record<BlockerResolvedBy, string> = {
  validation_run: '验证运行',
  manual: '人工声明',
};

function evidenceBlockers(state: TaskDecisionState | undefined): TaskBlocker[] {
  return (state?.active_blockers ?? []).filter((blocker) => blocker.kind !== 'manual_decision');
}

function closureFor(
  state: TaskDecisionState | undefined,
  blockerId: string,
): BlockerClosure | undefined {
  return state?.blocker_closures.find((closure) => closure.blocker_id === blockerId);
}

function initialProject(): string {
  const query = window.location.hash.split('?')[1] ?? '';
  return new URLSearchParams(query).get('project') ?? '';
}

function splitConstraints(value: string): string[] {
  return value
    .split(',')
    .map((item) => item.trim())
    .filter(Boolean);
}

function errorMessage(error: unknown): string {
  return error instanceof Error ? error.message : String(error);
}

function shortId(value: string): string {
  return value.length > 22 ? `${value.slice(0, 14)}…${value.slice(-6)}` : value;
}

function TargetColumn({
  title,
  verdict,
  exposure,
  candidates,
  unknowns,
}: {
  title: string;
  verdict: string;
  exposure: string;
  candidates: Array<{ algorithm_id: string; parameter_sets: string[]; role?: string | null }>;
  unknowns: string[];
}) {
  return (
    <div className="migration-target">
      <h4>{title}</h4>
      <p>
        <span className="muted">结论</span> <strong>{verdict}</strong>
        <br />
        <span className="muted">暴露</span> {exposure}
      </p>
      <p className="muted">候选</p>
      {candidates.length ? (
        <ul className="list">
          {candidates.map((candidate) => (
            <li key={`${candidate.algorithm_id}-${candidate.role ?? ''}`}>
              {candidate.algorithm_id}
              {candidate.role ? ` / ${candidate.role}` : ''}
              {candidate.parameter_sets.length
                ? `（${candidate.parameter_sets.join('、')}）`
                : '（参数集未知）'}
            </li>
          ))}
        </ul>
      ) : (
        <p className="muted">无候选；未知项保留。</p>
      )}
      {unknowns.length ? (
        <p className="notice notice--warning">未知项：{unknowns.join('；')}</p>
      ) : null}
    </div>
  );
}

function ComparisonBlock({ comparison }: { comparison: AssetComparison }) {
  return (
    <div className="migration-comparison">
      <div className="migration-split">
        {comparison.options.map((option) => (
          <TargetColumn
            key={option.target}
            title={`${TARGET_LABELS[option.target]} 独立结论`}
            verdict={option.verdict}
            exposure={option.exposure}
            candidates={option.candidates}
            unknowns={option.unknowns}
          />
        ))}
      </div>

      <h4>七个差异维度</h4>
      <div className="table-scroll">
        <table className="table table--compact">
          <thead>
            <tr>
              <th>维度</th>
              <th>PQC</th>
              <th>国密</th>
              <th>共同项</th>
              <th>说明</th>
            </tr>
          </thead>
          <tbody>
            {comparison.differences.map((difference) => (
              <tr key={difference.dimension}>
                <td>{DIMENSION_LABELS[difference.dimension]}</td>
                <td>{difference.pqc_summary.join('；') || '—'}</td>
                <td>{difference.guomi_summary.join('；') || '—'}</td>
                <td>{difference.shared.join('；') || '—'}</td>
                <td>{difference.difference}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {comparison.shared_prerequisites.length ? (
        <>
          <h4>共同前置任务</h4>
          <ul className="list">
            {comparison.shared_prerequisites.map((prerequisite) => (
              <li key={prerequisite.prerequisite_id}>
                {prerequisite.description}
                <span className="muted">
                  {' '}
                  · {prerequisite.dimensions.map((item) => DIMENSION_LABELS[item]).join('、')}
                </span>
              </li>
            ))}
          </ul>
        </>
      ) : null}

      {comparison.conflicts.length ? (
        <>
          <h4>显式冲突</h4>
          <ul className="list">
            {comparison.conflicts.map((conflict) => (
              <li key={conflict.conflict_id}>
                <strong>{CONFLICT_KIND_LABELS[conflict.kind] ?? conflict.kind}</strong>
                {' · '}
                {conflict.severity === 'blocking' ? '阻塞' : '评审'}：{conflict.description}
                <br />
                <span className="muted">处理：{conflict.resolution}</span>
              </li>
            ))}
          </ul>
        </>
      ) : null}

      {comparison.unknowns.length ? (
        <p className="notice notice--warning">比较层未知项：{comparison.unknowns.join('；')}</p>
      ) : null}

      {comparison.mixed_schemes.length ? (
        <>
          <h4>混合方案（只生成联合评审，不判安全）</h4>
          {comparison.mixed_schemes.map((scheme) => (
            <div className="migration-scheme" key={scheme.scheme_id}>
              <p>
                <strong>{scheme.scheme_id}</strong> · {scheme.pattern}
                <span className="badge badge--queued">review_required</span>
                <span className="badge badge--failed">禁止自动启用</span>
              </p>
              <p>
                算法：{scheme.pqc_algorithm_ids.join('、')} +{' '}
                {scheme.guomi_algorithm_ids.join('、')}
              </p>
              <p>协议依据：{scheme.protocol_basis.map((item) => item.identifier).join('；')}</p>
              <p>安全证明要求：{scheme.required_security_evidence.join('；')}</p>
              <p>协议适配：{scheme.protocol_requirements.join('；')}</p>
              <p className="muted">限制：{scheme.limitations.join('；')}</p>
            </div>
          ))}
        </>
      ) : null}
    </div>
  );
}

function AssessmentCard({ item }: { item: DualAssetAssessment }) {
  return (
    <details className="panel migration-asset">
      <summary>
        <strong>{item.asset.algorithm_id}</strong>
        <span className="badge badge--queued">{item.asset.usage_type}</span>
        {item.comparison ? (
          <span className="badge badge--completed">
            {OUTCOME_LABELS[item.comparison.outcome] ?? item.comparison.outcome}
          </span>
        ) : null}
        <span className="muted mono">{shortId(item.asset.asset_id)}</span>
      </summary>
      {item.comparison ? (
        <ComparisonBlock comparison={item.comparison} />
      ) : (
        <div className="migration-split">
          {item.pqc ? (
            <TargetColumn
              title="PQC 独立结论"
              verdict={item.pqc.verdict}
              exposure={item.pqc.exposure}
              candidates={item.pqc.candidates}
              unknowns={item.pqc.unknowns}
            />
          ) : null}
          {item.guomi ? (
            <TargetColumn
              title="国密独立结论"
              verdict={item.guomi.verdict}
              exposure={item.guomi.exposure}
              candidates={item.guomi.candidates}
              unknowns={item.guomi.unknowns}
            />
          ) : null}
        </div>
      )}
      <p className="muted">{item.limitations.join('；')}</p>
    </details>
  );
}

function ImpactGraphCanvas({ graph }: { graph: ImpactGraph }) {
  const nodes = graph.nodes.slice(0, IMPACT_NODE_LIMIT);
  const nodeById = new Map(nodes.map((node) => [node.node_id, node]));
  const kinds = ['asset', 'component', 'library', 'protocol', 'source', 'task'] as const;
  const columns = new Map<string, string[]>();
  for (const kind of kinds) columns.set(kind, []);
  for (const node of nodes) columns.get(node.kind)?.push(node.node_id);
  const positions = new Map<string, { x: number; y: number }>();
  const maxRows = Math.max(1, ...[...columns.values()].map((items) => items.length));
  for (const [columnIndex, kind] of kinds.entries()) {
    const column = columns.get(kind) ?? [];
    for (const [rowIndex, nodeId] of column.entries()) {
      positions.set(nodeId, { x: 16 + columnIndex * 190, y: 18 + rowIndex * 34 });
    }
  }
  const width = 16 + kinds.length * 190;
  const height = 24 + maxRows * 34;
  return (
    <div className="impact-graph">
      <div className="table-scroll">
        <svg
          role="img"
          aria-label="迁移影响范围图"
          viewBox={`0 0 ${String(width)} ${String(height)}`}
          width={width}
          height={height}
        >
          {graph.edges.map((edge) => {
            const source = positions.get(edge.source_id);
            const target = positions.get(edge.target_id);
            if (
              !source ||
              !target ||
              !nodeById.has(edge.source_id) ||
              !nodeById.has(edge.target_id)
            ) {
              return null;
            }
            return (
              <line
                key={edge.edge_id}
                className={`impact-edge impact-edge--${edge.relation}`}
                x1={source.x}
                y1={source.y}
                x2={target.x}
                y2={target.y}
              />
            );
          })}
          {nodes.map((node) => {
            const position = positions.get(node.node_id);
            if (!position) return null;
            return (
              <g key={node.node_id} transform={`translate(${position.x},${position.y})`}>
                <rect
                  className={`impact-node impact-node--${node.kind}`}
                  width={170}
                  height={24}
                  rx={4}
                />
                <text className="impact-node__label" x={6} y={16}>
                  {node.label.length > 22 ? `${node.label.slice(0, 22)}…` : node.label}
                </text>
              </g>
            );
          })}
        </svg>
      </div>
      <p className="muted">
        节点 {graph.nodes.length} · 边 {graph.edges.length} · 资产 {graph.asset_count} · 受影响组件{' '}
        {graph.component_count}
        {graph.truncated ? ' · 图已截断，完整范围见 HTML/JSON 报告。' : ''}
      </p>
      <p className="muted">{graph.limitation}</p>
    </div>
  );
}

export function Migration() {
  const scope = useOptionalProjectScope();
  const scopedProjects = scope?.projects;
  const projectsLoader = useCallback(
    () => (scopedProjects ? Promise.resolve(scopedProjects) : api.projects.list()),
    [scopedProjects],
  );
  const {
    data: projects,
    error: projectsError,
    loading: projectsLoading,
  } = useAsync(projectsLoader);
  const [projectId, setProjectId] = useState(initialProject);
  const [profile, setProfile] = useState<PolicyProfile>('pqc+guomi');
  const [pqcProtocol, setPqcProtocol] = useState('');
  const [pqcYears, setPqcYears] = useState('');
  const [guomiProtocol, setGuomiProtocol] = useState('');
  const [runtime, setRuntime] = useState<
    '' | 'gmssl' | 'tongsuo' | 'openssl' | 'other' | 'unknown'
  >('');
  const [keyConstraints, setKeyConstraints] = useState('');
  const [dataFormat, setDataFormat] = useState('');
  const [planVersion, setPlanVersion] = useState('1');
  const [assessment, setAssessment] = useState<DualProjectAssessmentPage | null>(null);
  const [assessmentProjectId, setAssessmentProjectId] = useState('');
  const [assessmentLoading, setAssessmentLoading] = useState(false);
  const [assessmentError, setAssessmentError] = useState('');
  const [planPage, setPlanPage] = useState<MigrationPlanPage | null>(null);
  const [planProjectId, setPlanProjectId] = useState('');
  const [planSnapshot, setPlanSnapshot] = useState<MigrationPlanView | null>(null);
  const [allStates, setAllStates] = useState<TaskDecisionState[]>([]);
  const [pageIndex, setPageIndex] = useState(0);
  const [planLoading, setPlanLoading] = useState(false);
  const [planError, setPlanError] = useState('');
  const [selectedTask, setSelectedTask] = useState<PlanTask | null>(null);
  const [decision, setDecision] = useState<DecisionOutcome>('accepted');
  const [decisionReason, setDecisionReason] = useState('');
  const [decisionOwner, setDecisionOwner] = useState('');
  const [decisionStatus, setDecisionStatus] = useState<TaskStatus>('not_started');
  const [decisionMessage, setDecisionMessage] = useState('');
  const [deciding, setDeciding] = useState(false);
  const [taskTarget, setTaskTarget] = useState<'all' | 'pqc' | 'guomi' | 'shared'>('all');
  const [assetFilter, setAssetFilter] = useState('');
  const [blockerTarget, setBlockerTarget] = useState<TaskBlocker | null>(null);
  const [closeSource, setCloseSource] = useState<BlockerResolvedBy>('manual');
  const [closeRunId, setCloseRunId] = useState('');
  const [closeNote, setCloseNote] = useState('');
  const [closeOwner, setCloseOwner] = useState('');
  const [closeMessage, setCloseMessage] = useState('');
  const [closingBlocker, setClosingBlocker] = useState(false);
  const [taskRuns, setTaskRuns] = useState<ValidationRunRecord[]>([]);
  const [runsNote, setRunsNote] = useState('');
  const [batchOpen, setBatchOpen] = useState(false);
  const [batchDecision, setBatchDecision] = useState<DecisionOutcome>('accepted');
  const [batchStatus, setBatchStatus] = useState<TaskStatus>('not_started');
  const [batchOwner, setBatchOwner] = useState('');
  const [batchReason, setBatchReason] = useState('');
  const [batchConfirmed, setBatchConfirmed] = useState(false);
  const [batchMessage, setBatchMessage] = useState('');
  const [batching, setBatching] = useState(false);
  const decisionPanelRef = useRef<HTMLElement | null>(null);

  useEffect(() => {
    if (!selectedTask) return;
    const handle = window.setTimeout(() => {
      decisionPanelRef.current?.scrollIntoView?.({ behavior: 'smooth', block: 'start' });
    }, 0);
    return () => window.clearTimeout(handle);
  }, [selectedTask]);

  const effectiveProjectId =
    scope?.selectedProjectId || '' || projectId || projects?.[0]?.project_id || '';
  const planVersionsLoader = useCallback(
    () =>
      effectiveProjectId ? api.projects.migrationPlans(effectiveProjectId) : Promise.resolve([]),
    [effectiveProjectId],
  );
  const {
    data: planVersions,
    loading: planVersionsLoading,
    reload: reloadPlanVersions,
  } = useAsync(planVersionsLoader);
  const stateById = useMemo(() => {
    const map = new Map<string, TaskDecisionState>();
    for (const state of allStates) map.set(state.task_id, state);
    return map;
  }, [allStates]);

  const buildRequest = (): DualAssessmentRequest => ({
    profile,
    pqc_context:
      profile === 'guomi'
        ? null
        : {
            deployment_protocol: pqcProtocol.trim() || null,
            data_confidentiality_years: pqcYears ? Number(pqcYears) : null,
          },
    guomi_context:
      profile === 'pqc'
        ? null
        : {
            deployment_protocol: guomiProtocol.trim() || null,
            target_runtime: runtime || null,
            key_management_constraints: splitConstraints(keyConstraints),
            data_format_constraints: splitConstraints(dataFormat),
          },
  });

  const runAssessment = async () => {
    setAssessmentError('');
    if (!effectiveProjectId) {
      setAssessmentError('请选择一个项目');
      return;
    }
    setAssessmentLoading(true);
    try {
      const result = await api.projects.assessCombined(
        effectiveProjectId,
        buildRequest(),
        PAGE_SIZE,
        0,
      );
      setAssessment(result);
      setAssessmentProjectId(effectiveProjectId);
    } catch (error) {
      setAssessmentError(errorMessage(error));
    } finally {
      setAssessmentLoading(false);
    }
  };

  const loadPlan = async (version: number, options: { resetView?: boolean } = {}) => {
    const resetView = options.resetView ?? true;
    setPlanError('');
    setPlanLoading(true);
    try {
      const [collection, snapshot] = await Promise.all([
        api.projects.migrationPlanTaskStates(effectiveProjectId, version),
        api.projects.migrationPlanSnapshot(effectiveProjectId, version),
      ]);
      setPlanPage(collection.page);
      setAllStates(collection.task_states);
      setPlanProjectId(effectiveProjectId);
      setPlanSnapshot(snapshot);
      if (resetView) {
        setPageIndex(0);
        setSelectedTask(null);
        setBlockerTarget(null);
        setBatchConfirmed(false);
      } else {
        setSelectedTask((current) =>
          current
            ? (snapshot.plan.tasks.find((task) => task.task_id === current.task_id) ?? null)
            : null,
        );
      }
    } catch (error) {
      setPlanError(errorMessage(error));
    } finally {
      setPlanLoading(false);
    }
  };

  const generatePlan = async () => {
    setPlanError('');
    if (!effectiveProjectId) {
      setPlanError('请选择一个项目');
      return;
    }
    const version = Number(planVersion);
    if (!Number.isInteger(version) || version < 1) {
      setPlanError('计划版本必须是正整数');
      return;
    }
    setPlanLoading(true);
    try {
      await api.projects.createMigrationPlan(
        effectiveProjectId,
        { ...buildRequest(), plan_version: version },
        PAGE_SIZE,
        0,
      );
      const [collection, snapshot] = await Promise.all([
        api.projects.migrationPlanTaskStates(effectiveProjectId, version),
        api.projects.migrationPlanSnapshot(effectiveProjectId, version),
      ]);
      setPlanPage(collection.page);
      setAllStates(collection.task_states);
      setPlanProjectId(effectiveProjectId);
      setPlanSnapshot(snapshot);
      setPageIndex(0);
      setSelectedTask(null);
      setBlockerTarget(null);
      setBatchConfirmed(false);
      reloadPlanVersions();
      setTaskTarget('all');
      setAssetFilter('');
    } catch (error) {
      setPlanError(errorMessage(error));
    } finally {
      setPlanLoading(false);
    }
  };

  const openDecision = (task: PlanTask) => {
    const state = stateById.get(task.task_id);
    const existing = state?.decision;
    setSelectedTask(task);
    setDecision(existing?.decision ?? 'accepted');
    setDecisionReason(existing?.reason ?? '');
    setDecisionOwner(existing?.owner ?? '');
    setDecisionStatus(existing?.status ?? 'not_started');
    setDecisionMessage('');
    setBlockerTarget(null);
    setCloseMessage('');
  };

  const openBlockerForm = async (task: PlanTask, blocker: TaskBlocker) => {
    setBlockerTarget(blocker);
    setCloseSource(blocker.kind === 'protocol_proof' ? 'validation_run' : 'manual');
    setCloseRunId('');
    setCloseNote('');
    setCloseOwner(decisionOwner || '');
    setCloseMessage('');
    setTaskRuns([]);
    setRunsNote('');
    if (blocker.kind !== 'protocol_proof' || !planPage) return;
    try {
      const detail = await api.validation.task(
        effectiveProjectId,
        planPage.plan_version,
        task.task_id,
      );
      const passed = detail.runs.filter(
        (run) => run.status === 'passed' && run.test_type === 'protocol_handshake',
      );
      setTaskRuns(passed);
      if (!passed.length) {
        setRunsNote('该任务还没有通过的协议握手运行；可先去迁移验证页运行，或改用人工声明。');
      }
    } catch (error) {
      setRunsNote(errorMessage(error));
    }
  };

  const submitBlockerClosure = async () => {
    if (!selectedTask || !planPage || !blockerTarget) return;
    setCloseMessage('');
    if (!closeOwner.trim()) {
      setCloseMessage('解除人不能为空');
      return;
    }
    if (closeSource === 'validation_run') {
      if (!closeRunId) {
        setCloseMessage('请选择一条通过的协议握手运行');
        return;
      }
    } else {
      if (closeNote.trim().length < 10) {
        setCloseMessage('人工声明至少 10 个字符，需说明事实来源或已核对的范围');
        return;
      }
    }
    setClosingBlocker(true);
    try {
      const response = await api.projects.closeMigrationBlocker(
        effectiveProjectId,
        planPage.plan_version,
        selectedTask.task_id,
        blockerTarget.blocker_id,
        closeSource === 'validation_run'
          ? { resolved_by: 'validation_run', run_id: closeRunId, owner: closeOwner.trim() }
          : { resolved_by: 'manual', note: closeNote.trim(), owner: closeOwner.trim() },
      );
      setCloseMessage(
        `已解除「${BLOCKER_KIND_LABELS[blockerTarget.kind] ?? blockerTarget.kind}」：${
          EVIDENCE_SOURCE_LABELS[response.closure?.resolved_by ?? closeSource]
        }；计划状态 ${PLAN_STATUS_LABELS[response.plan_status]}`,
      );
      setBlockerTarget(null);
      await loadPlan(planPage.plan_version, { resetView: false });
    } catch (error) {
      setCloseMessage(errorMessage(error));
    } finally {
      setClosingBlocker(false);
    }
  };

  const reopenBlockerClosure = async (task: PlanTask, blockerId: string) => {
    if (!planPage) return;
    setCloseMessage('');
    try {
      await api.projects.reopenMigrationBlocker(
        effectiveProjectId,
        planPage.plan_version,
        task.task_id,
        blockerId,
      );
      setCloseMessage('已撤销解除，该证据重新计为未解除。');
      await loadPlan(planPage.plan_version, { resetView: false });
    } catch (error) {
      setCloseMessage(errorMessage(error));
    }
  };

  const submitBatchDecision = async () => {
    if (!planPage || !batchTasks.length) return;
    setBatchMessage('');
    if (batchReason.trim().length < 3) {
      setBatchMessage('理由至少 3 个字符');
      return;
    }
    if (!batchOwner.trim()) {
      setBatchMessage('负责人不能为空');
      return;
    }
    if (!batchConfirmed) {
      setBatchMessage('请先确认：批量写入会覆盖这些任务已有的决策');
      return;
    }
    setBatching(true);
    try {
      const response = await api.projects.decideMigrationTasks(
        effectiveProjectId,
        planPage.plan_version,
        {
          task_ids: batchTasks.map((task) => task.task_id),
          decision: batchDecision,
          reason: batchReason.trim(),
          owner: batchOwner.trim(),
          status: batchStatus,
        },
      );
      setBatchMessage(
        `已批量记录 ${response.applied} 条（累计 ${response.decisions_total} 条决策）：` +
          `${batchDecision === 'accepted' ? '接受' : '拒绝'} / ${STATUS_LABELS[batchStatus]}` +
          `；计划状态 ${PLAN_STATUS_LABELS[response.plan_status]}`,
      );
      setBatchConfirmed(false);
      await loadPlan(planPage.plan_version, { resetView: false });
    } catch (error) {
      setBatchMessage(errorMessage(error));
    } finally {
      setBatching(false);
    }
  };

  const submitDecision = async () => {
    if (!selectedTask || !planPage) return;
    setDecisionMessage('');
    if (decisionReason.trim().length < 3) {
      setDecisionMessage('理由至少 3 个字符');
      return;
    }
    if (!decisionOwner.trim()) {
      setDecisionMessage('负责人不能为空');
      return;
    }
    setDeciding(true);
    try {
      const response = await api.projects.decideMigrationTask(
        effectiveProjectId,
        planPage.plan_version,
        selectedTask.task_id,
        {
          decision,
          reason: decisionReason.trim(),
          owner: decisionOwner.trim(),
          status: decisionStatus,
        },
      );
      setDecisionMessage(
        `已记录：${response.decision.decision} / ${response.decision.status} / ${response.decision.owner}`,
      );
      setDecisionStatus(response.decision.status);
      await loadPlan(planPage.plan_version, { resetView: false });
    } catch (error) {
      setDecisionMessage(errorMessage(error));
    } finally {
      setDeciding(false);
    }
  };

  const assetQuery = assetFilter.trim().toLowerCase();
  const allTasks = planSnapshot?.plan.tasks ?? [];
  const filteredTasks = allTasks.filter(
    (task) =>
      (taskTarget === 'all' || task.target === taskTarget) &&
      (assetQuery === '' || task.asset_id.toLowerCase().includes(assetQuery)),
  );
  const totalPages = Math.max(1, Math.ceil(filteredTasks.length / PAGE_SIZE));
  const currentPage = Math.min(pageIndex, totalPages - 1);
  const pageTasks = filteredTasks.slice(
    currentPage * PAGE_SIZE,
    currentPage * PAGE_SIZE + PAGE_SIZE,
  );
  const batchTasks = filteredTasks;
  const filterActive = taskTarget !== 'all' || assetQuery !== '';
  const selectedState = selectedTask ? stateById.get(selectedTask.task_id) : undefined;
  const selectedEvidence = evidenceBlockers(selectedState);
  const selectedResolved = selectedState?.resolved_blockers ?? [];

  return (
    <div className="page page--wide">
      <header className="page__header">
        <div className="page__heading">
          <span className="page__eyebrow">DUAL-TARGET MIGRATION PLAN</span>
          <h1 className="page__title">双目标迁移计划</h1>
          <p className="page__subtitle">
            同一资产并列保留 PQC 与 Guomi 两套独立结论；比较层只生成差异、共同前置、冲突与评审任务，
            不合并 verdict，不自动改码、改配置或启用混合方案。
          </p>
        </div>
        <span className="badge badge--queued">编排与人工决策</span>
      </header>

      <form
        className="panel"
        onSubmit={(event) => {
          event.preventDefault();
          void runAssessment();
        }}
      >
        <h2 className="panel__title">评估与计划上下文</h2>
        <p className="panel__note">
          两套上下文分别保留；未填写的事实进入 unknown，不会被默认成安全。计划版本一旦生成即不可变，
          同版本不同输入会被拒绝。
        </p>
        <div className="filter-bar">
          <label>
            项目
            <select
              aria-label="迁移计划项目"
              value={effectiveProjectId}
              onChange={(event) => {
                setProjectId(event.target.value);
                scope?.selectProject(event.target.value);
                setAssessment(null);
                setAssessmentProjectId('');
                setPlanPage(null);
                setPlanProjectId('');
                setPlanSnapshot(null);
                setAllStates([]);
                setPageIndex(0);
                setSelectedTask(null);
                setBlockerTarget(null);
                setBatchConfirmed(false);
              }}
            >
              <option value="">请选择</option>
              {projects?.map((project) => (
                <option value={project.project_id} key={project.project_id}>
                  {project.name}
                </option>
              ))}
            </select>
          </label>
          <label>
            Profile
            <select
              aria-label="双目标 profile"
              value={profile}
              onChange={(event) => {
                setProfile(event.target.value as PolicyProfile);
                setAssessment(null);
              }}
            >
              <option value="pqc+guomi">pqc+guomi（并列比较）</option>
              <option value="pqc">仅 PQC</option>
              <option value="guomi">仅国密</option>
            </select>
          </label>
          {profile !== 'guomi' ? (
            <>
              <label>
                PQC 协议
                <input
                  aria-label="PQC 部署协议"
                  value={pqcProtocol}
                  onChange={(event) => setPqcProtocol(event.target.value)}
                  placeholder="例如 TLS 1.3"
                />
              </label>
              <label>
                数据保密年限
                <input
                  aria-label="PQC 数据保密年限"
                  value={pqcYears}
                  onChange={(event) => setPqcYears(event.target.value)}
                  inputMode="numeric"
                  placeholder="例如 10"
                />
              </label>
            </>
          ) : null}
          {profile !== 'pqc' ? (
            <>
              <label>
                国密协议
                <input
                  aria-label="国密部署协议"
                  value={guomiProtocol}
                  onChange={(event) => setGuomiProtocol(event.target.value)}
                  placeholder="例如 TLCP 1.1"
                />
              </label>
              <label>
                目标运行时
                <select
                  aria-label="国密目标运行时"
                  value={runtime}
                  onChange={(event) => setRuntime(event.target.value as typeof runtime)}
                >
                  <option value="">未知（保留为 unknown）</option>
                  <option value="gmssl">GmSSL</option>
                  <option value="tongsuo">Tongsuo</option>
                  <option value="openssl">OpenSSL</option>
                  <option value="other">其他</option>
                  <option value="unknown">明确未知</option>
                </select>
              </label>
              <label>
                密钥管理约束
                <input
                  aria-label="国密密钥管理约束"
                  value={keyConstraints}
                  onChange={(event) => setKeyConstraints(event.target.value)}
                  placeholder="逗号分隔"
                />
              </label>
              <label>
                数据格式约束
                <input
                  aria-label="国密数据格式约束"
                  value={dataFormat}
                  onChange={(event) => setDataFormat(event.target.value)}
                  placeholder="逗号分隔"
                />
              </label>
            </>
          ) : null}
          <label>
            计划版本
            <input
              aria-label="计划版本"
              value={planVersion}
              onChange={(event) => setPlanVersion(event.target.value)}
              inputMode="numeric"
            />
          </label>
          <button type="submit" className="button" disabled={assessmentLoading}>
            {assessmentLoading ? '比较中…' : '运行双目标比较'}
          </button>
          <button
            type="button"
            className="button button--primary"
            disabled={planLoading}
            onClick={() => void generatePlan()}
          >
            {planLoading ? '生成中…' : '生成迁移计划'}
          </button>
        </div>
        {assessmentError ? <ErrorBlock message={assessmentError} /> : null}
        {planError ? <ErrorBlock message={planError} /> : null}
      </form>

      {projectsLoading ? <LoadingBlock /> : null}
      {projectsError ? <ErrorBlock message={projectsError} /> : null}
      {!projectsLoading && projects?.length === 0 ? (
        <EmptyBlock>还没有项目。请先在“项目”页面添加并扫描。</EmptyBlock>
      ) : null}

      {assessmentLoading ? <LoadingBlock /> : null}
      {assessment && assessmentProjectId === effectiveProjectId ? (
        <>
          <section className="cards" aria-label="双目标评估摘要">
            <div className="metric">
              <span className="metric__label">并列评估资产</span>
              <span className="metric__value">{assessment.total}</span>
              <span className="metric__hint">
                当前页 {assessment.returned} · profile {assessment.profile}
              </span>
            </div>
            <div className="metric">
              <span className="metric__label">PQC 规则包</span>
              <span className="metric__value metric__value--na">
                {assessment.pqc_rule_pack_version ?? '未选择'}
              </span>
              <span className="metric__hint">{assessment.pqc_rule_pack_id ?? '—'}</span>
            </div>
            <div className="metric">
              <span className="metric__label">国密规则包</span>
              <span className="metric__value metric__value--na">
                {assessment.guomi_rule_pack_version ?? '未选择'}
              </span>
              <span className="metric__hint">{assessment.guomi_rule_pack_id ?? '—'}</span>
            </div>
            <div className="metric">
              <span className="metric__label">显式冲突</span>
              <span className="metric__value">
                {Object.values(assessment.conflict_counts).reduce((sum, value) => sum + value, 0)}
              </span>
              <span className="metric__hint">
                混合方案 {assessment.mixed_scheme_count} 个（均需评审）
              </span>
            </div>
          </section>
          <section className="panel">
            <h2 className="panel__title">比较结论分布</h2>
            <p>
              {Object.entries(assessment.outcome_counts)
                .map(([name, count]) => `${OUTCOME_LABELS[name] ?? name} ${count}`)
                .join('；') || '没有可比较资产'}
            </p>
            <p className="muted">{assessment.limitation}</p>
            <p className="muted">合规声明：否。静态工程证据不构成认证，也不证明运行时执行。</p>
          </section>
          {assessment.items.map((item) => (
            <AssessmentCard item={item} key={item.dual_id} />
          ))}
        </>
      ) : null}

      {planVersionsLoading ? <LoadingBlock /> : null}
      {planVersions?.length ? (
        <section className="panel">
          <h2 className="panel__title">已保存的计划版本</h2>
          <div className="button-row">
            {planVersions.map((version) => (
              <button
                type="button"
                className="button button--small"
                key={version.plan_version}
                onClick={() => {
                  setPlanVersion(String(version.plan_version));
                  void loadPlan(version.plan_version);
                }}
              >
                v{version.plan_version}
              </button>
            ))}
          </div>
        </section>
      ) : null}

      {planLoading ? <LoadingBlock /> : null}
      {planPage && planProjectId === effectiveProjectId ? (
        <>
          <section className="cards" aria-label="迁移计划摘要">
            <div className="metric">
              <span className="metric__label">计划状态</span>
              <span className="metric__value metric__value--na">
                {PLAN_STATUS_LABELS[planPage.plan_status]}
              </span>
              <span className="metric__hint">
                v{planPage.plan_version} · {planPage.profile}
                <br />
                证据未解除 {planPage.blockers_open} · 已解除 {planPage.blockers_closed}
              </span>
            </div>
            <div className="metric">
              <span className="metric__label">迁移任务</span>
              <span className="metric__value">{planPage.summary.tasks_total}</span>
              <span className="metric__hint">
                PQC {planPage.summary.tasks_by_target.pqc ?? 0} · 国密{' '}
                {planPage.summary.tasks_by_target.guomi ?? 0} · 共同{' '}
                {planPage.summary.tasks_by_target.shared ?? 0}
              </span>
            </div>
            <div className="metric">
              <span className="metric__label">人工决策</span>
              <span className="metric__value">{planPage.decisions.length}</span>
              <span className="metric__hint">
                接受 {planPage.summary.decisions_accepted} · 拒绝{' '}
                {planPage.summary.decisions_rejected}
              </span>
            </div>
            <div className="metric">
              <span className="metric__label">影响范围</span>
              <span className="metric__value">
                {planSnapshot?.plan.impact_graph.nodes.length ?? 0}
              </span>
              <span className="metric__hint">
                节点；组件 {planPage.summary.impact_components}；未知资产{' '}
                {planPage.summary.unknown_assets}
              </span>
            </div>
          </section>

          <section className="panel">
            <div className="panel__header">
              <div>
                <h2 className="panel__title">计划 {planPage.plan_id}</h2>
                <p className="panel__note">
                  规则包 {planPage.migration_rule_pack_id} {planPage.migration_rule_pack_version} ·
                  input digest {shortId(planPage.input_digest)}
                </p>
              </div>
              <div className="button-row">
                <a
                  className="button button--small"
                  href={api.projects.migrationReportUrl(
                    effectiveProjectId,
                    planPage.plan_version,
                    'json',
                  )}
                  target="_blank"
                  rel="noreferrer"
                >
                  JSON 报告
                </a>
                <a
                  className="button button--small"
                  href={api.projects.migrationReportUrl(
                    effectiveProjectId,
                    planPage.plan_version,
                    'html',
                  )}
                  target="_blank"
                  rel="noreferrer"
                >
                  HTML 报告
                </a>
              </div>
            </div>
            <p className="notice notice--warning">
              本页只记录计划与人工决定；不会修改代码、配置、证书或密钥，也不会自动启用混合方案。
              任务标记“已完成”仅表示人工状态，不是迁移验证通过。
            </p>
            {planPage.limitations.length ? (
              <div className="notice notice--warning">
                <strong>本版本的边界（计划快照自带）</strong>
                <ul className="list">
                  {planPage.limitations.map((item) => (
                    <li key={item}>{item}</li>
                  ))}
                </ul>
                <p className="muted">
                  “证据不足阻塞”来自计划内的未知事实、冲突与协议证明缺口。下方任务面板可解除这些证据：
                  协议证明可引用同一任务通过的协议握手运行，其余类型需提交人工声明；解除只说明“有依据”，
                  不代表迁移完成，也不会自动改码。任务标记完成不会越过未解除的证据。
                </p>
              </div>
            ) : null}
            <div className="filter-bar filter-bar--secondary">
              <label>
                任务目标
                <select
                  aria-label="任务目标筛选"
                  value={taskTarget}
                  onChange={(event) => {
                    setTaskTarget(event.target.value as typeof taskTarget);
                    setPageIndex(0);
                    setSelectedTask(null);
                    setBlockerTarget(null);
                    setBatchConfirmed(false);
                  }}
                >
                  <option value="all">全部</option>
                  <option value="pqc">PQC</option>
                  <option value="guomi">国密</option>
                  <option value="shared">共同</option>
                </select>
              </label>
              <label>
                资产
                <input
                  aria-label="任务资产筛选"
                  value={assetFilter}
                  onChange={(event) => {
                    setAssetFilter(event.target.value);
                    setPageIndex(0);
                    setSelectedTask(null);
                    setBlockerTarget(null);
                    setBatchConfirmed(false);
                  }}
                  placeholder="资产 ID 片段"
                />
              </label>
              <button
                type="button"
                className="button"
                disabled={!allTasks.length}
                title={allTasks.length ? undefined : '计划快照加载后可批量决策'}
                onClick={() => {
                  setBatchOpen((open) => !open);
                  setBatchMessage('');
                }}
              >
                {batchOpen ? '收起批量决策' : '批量决策'}
              </button>
            </div>
            <p className="muted">
              筛选作用于完整计划快照（{filteredTasks.length} / {allTasks.length} 条任务）；表格每页{' '}
              {PAGE_SIZE} 条，批量决策与筛选范围一致。
            </p>
            {batchOpen ? (
              <div className="notice notice--warning">
                <strong>批量决策</strong>
                <p className="muted">
                  对上方筛选后的完整计划任务写入同一条决定（不是当前页 {PAGE_SIZE}{' '}
                  条）；会覆盖这些任务已有的决策，不解除证据，也不改变任务执行状态。
                </p>
                <div className="filter-bar">
                  <label>
                    决定
                    <select
                      aria-label="批量决定"
                      value={batchDecision}
                      onChange={(event) => {
                        const next = event.target.value as DecisionOutcome;
                        setBatchDecision(next);
                        setBatchStatus(next === 'rejected' ? 'not_applicable' : 'not_started');
                        setBatchConfirmed(false);
                      }}
                    >
                      <option value="accepted">接受</option>
                      <option value="rejected">拒绝</option>
                    </select>
                  </label>
                  <label>
                    状态
                    <select
                      aria-label="批量决策后的任务状态"
                      value={batchStatus}
                      onChange={(event) => setBatchStatus(event.target.value as TaskStatus)}
                    >
                      <option value="not_started">未开始（not_started）</option>
                      <option value="blocked">阻塞（blocked）</option>
                      <option value="in_progress">进行中（in_progress）</option>
                      <option value="done">已完成（done，仅人工标记）</option>
                      <option value="not_applicable">不适用（not_applicable）</option>
                    </select>
                  </label>
                  <label>
                    负责人
                    <input
                      aria-label="批量决策负责人"
                      value={batchOwner}
                      onChange={(event) => setBatchOwner(event.target.value)}
                      placeholder="例如 alice"
                    />
                  </label>
                  <label>
                    理由
                    <input
                      aria-label="批量决策理由"
                      value={batchReason}
                      onChange={(event) => setBatchReason(event.target.value)}
                      placeholder="至少 3 个字符"
                    />
                  </label>
                </div>
                <div className="filter-bar">
                  <span className="muted">
                    范围：上方筛选后的 {batchTasks.length} 条（共 {allTasks.length} 个任务）
                  </span>
                  <button
                    type="button"
                    className="button button--primary"
                    disabled={batching || !batchTasks.length || !batchConfirmed}
                    onClick={() => void submitBatchDecision()}
                  >
                    {batching ? '写入中…' : `批量写入 ${batchTasks.length} 条`}
                  </button>
                </div>
                <label className="checkbox">
                  <input
                    type="checkbox"
                    checked={batchConfirmed}
                    onChange={(event) => setBatchConfirmed(event.target.checked)}
                  />
                  <span>
                    <strong>确认覆盖这些任务已有的决策</strong>
                    <small>
                      范围：{batchTasks.length} 条（当前筛选，共 {allTasks.length} 个任务）
                    </small>
                  </span>
                </label>
                {batchMessage ? <p className="notice notice--info">{batchMessage}</p> : null}
              </div>
            ) : null}
            {pageTasks.length ? (
              <div className="table-scroll">
                <table className="table table--compact">
                  <thead>
                    <tr>
                      <th>任务</th>
                      <th>资产</th>
                      <th>目标</th>
                      <th>阶段 / 类型</th>
                      <th>依赖</th>
                      <th>阻塞</th>
                      <th>有效状态</th>
                      <th>决策</th>
                      <th />
                    </tr>
                  </thead>
                  <tbody>
                    {pageTasks.map((task) => {
                      const state = stateById.get(task.task_id);
                      const openEvidence = evidenceBlockers(state);
                      return (
                        <tr
                          key={task.task_id}
                          className={
                            selectedTask?.task_id === task.task_id ? 'is-selected' : undefined
                          }
                        >
                          <td>
                            <strong>{task.title}</strong>
                            <br />
                            <span className="muted mono">{shortId(task.task_id)}</span>
                            <br />
                            <span className="muted">
                              规则 {task.source.traces[0]?.rule_id ?? '—'}
                              {task.source.traces.length > 1
                                ? ` +${String(task.source.traces.length - 1)}`
                                : ''}
                            </span>
                          </td>
                          <td>
                            <span className="mono">{shortId(task.asset_id)}</span>
                          </td>
                          <td>{TARGET_LABELS[task.target]}</td>
                          <td>
                            {PHASE_LABELS[task.phase]} / {KIND_LABELS[task.kind]}
                          </td>
                          <td>{task.depends_on.length}</td>
                          <td>
                            {openEvidence.length
                              ? openEvidence
                                  .map(
                                    (blocker) => BLOCKER_KIND_LABELS[blocker.kind] ?? blocker.kind,
                                  )
                                  .join('、')
                              : '—'}
                            {(state?.resolved_blockers.length ?? 0) > 0 ? (
                              <>
                                <br />
                                <span className="muted">
                                  已解除 {state?.resolved_blockers.length}
                                </span>
                              </>
                            ) : null}
                          </td>
                          <td>
                            <span
                              className={
                                state?.effective_status === 'blocked'
                                  ? 'badge badge--failed'
                                  : state?.effective_status === 'done'
                                    ? 'badge badge--completed'
                                    : 'badge badge--queued'
                              }
                            >
                              {STATUS_LABELS[state?.effective_status ?? 'not_started']}
                            </span>
                          </td>
                          <td>
                            {state?.decision ? (
                              <>
                                {state.decision.decision === 'accepted' ? '接受' : '拒绝'} /{' '}
                                {STATUS_LABELS[state.decision.status]}
                                <br />
                                <span className="muted">
                                  {state.decision.owner}：{state.decision.reason}
                                </span>
                              </>
                            ) : (
                              '尚未记录'
                            )}
                          </td>
                          <td>
                            <button
                              type="button"
                              className="button button--small"
                              onClick={() => openDecision(task)}
                            >
                              决策 / 证据
                            </button>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            ) : (
              <EmptyBlock>
                {filteredTasks.length
                  ? '当前页没有任务，请回到上一页。'
                  : '没有符合筛选条件的任务。'}
              </EmptyBlock>
            )}
            <nav className="pagination" aria-label="迁移任务分页">
              <button
                type="button"
                className="button button--small"
                disabled={currentPage === 0 || planLoading}
                onClick={() => {
                  setPageIndex(Math.max(0, currentPage - 1));
                  setSelectedTask(null);
                  setBlockerTarget(null);
                }}
              >
                上一页
              </button>
              <span>
                第 {currentPage + 1} / {totalPages} 页 ·{' '}
                {filterActive
                  ? `筛选后 ${filteredTasks.length} / 共 ${allTasks.length}`
                  : `共 ${allTasks.length}`}{' '}
                个任务
              </span>
              <button
                type="button"
                className="button button--small"
                disabled={currentPage + 1 >= totalPages || planLoading}
                onClick={() => {
                  setPageIndex(Math.min(totalPages - 1, currentPage + 1));
                  setSelectedTask(null);
                  setBlockerTarget(null);
                }}
              >
                下一页
              </button>
            </nav>
          </section>

          {selectedTask ? (
            <section className="panel" ref={decisionPanelRef} style={{ scrollMarginTop: '84px' }}>
              <h2 className="panel__title">任务决策与证据 · {selectedTask.title}</h2>
              <p className="panel__note">
                任务 {shortId(selectedTask.task_id)} · 资产 {shortId(selectedTask.asset_id)}。
                拒绝必须标记为 not_applicable；接受不能标记为 not_applicable。
                把状态标为“已完成”只是人工标记，不会越过未解除的证据，也不代表验证通过。
              </p>

              <h3>
                证据阻塞（{selectedEvidence.length} 未解除 / {selectedResolved.length} 已解除）
              </h3>
              {selectedEvidence.length ? (
                <ul className="list">
                  {selectedEvidence.map((blocker) => (
                    <li key={blocker.blocker_id}>
                      <strong>{BLOCKER_KIND_LABELS[blocker.kind] ?? blocker.kind}</strong>
                      <span className="muted mono"> {shortId(blocker.blocker_id)}</span>
                      <div>{blocker.description}</div>
                      {blocker.required_evidence.length ? (
                        <div className="muted">需提供：{blocker.required_evidence.join('；')}</div>
                      ) : null}
                      <div className="muted">
                        {blocker.kind === 'protocol_proof'
                          ? '解除方式：引用该任务通过的协议握手运行，或提交人工声明。'
                          : '解除方式：提交人工声明，说明事实来源与已核对的范围。'}
                      </div>
                      <button
                        type="button"
                        className="button button--small"
                        onClick={() => void openBlockerForm(selectedTask, blocker)}
                      >
                        解除此证据
                      </button>
                      {blockerTarget?.blocker_id === blocker.blocker_id ? (
                        <div className="notice notice--info">
                          <div className="filter-bar">
                            {blocker.kind === 'protocol_proof' ? (
                              <label>
                                依据
                                <select
                                  aria-label="证据解除依据"
                                  value={closeSource}
                                  onChange={(event) => {
                                    setCloseSource(event.target.value as BlockerResolvedBy);
                                    setCloseRunId('');
                                  }}
                                >
                                  <option value="validation_run">引用通过的协议握手运行</option>
                                  <option value="manual">人工声明</option>
                                </select>
                              </label>
                            ) : null}
                            {closeSource === 'validation_run' ? (
                              <label>
                                运行
                                <select
                                  aria-label="引用验证运行"
                                  value={closeRunId}
                                  onChange={(event) => setCloseRunId(event.target.value)}
                                >
                                  <option value="">请选择</option>
                                  {taskRuns.map((run) => (
                                    <option key={run.run_id} value={run.run_id}>
                                      {shortId(run.run_id)}
                                      {run.finished_at ? ` · ${run.finished_at}` : ''}
                                    </option>
                                  ))}
                                </select>
                              </label>
                            ) : (
                              <label>
                                声明
                                <input
                                  aria-label="人工声明"
                                  value={closeNote}
                                  onChange={(event) => setCloseNote(event.target.value)}
                                  placeholder="至少 10 个字符：事实来源、核对范围"
                                />
                              </label>
                            )}
                            <label>
                              解除人
                              <input
                                aria-label="证据解除人"
                                value={closeOwner}
                                onChange={(event) => setCloseOwner(event.target.value)}
                                placeholder="例如 alice"
                              />
                            </label>
                            <button
                              type="button"
                              className="button button--primary"
                              disabled={closingBlocker}
                              onClick={() => void submitBlockerClosure()}
                            >
                              {closingBlocker ? '提交中…' : '提交解除'}
                            </button>
                            <button
                              type="button"
                              className="button"
                              onClick={() => setBlockerTarget(null)}
                            >
                              取消
                            </button>
                          </div>
                          {runsNote ? <p className="muted">{runsNote}</p> : null}
                        </div>
                      ) : null}
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="muted">该任务没有未解除的证据阻塞。</p>
              )}
              {selectedResolved.length ? (
                <ul className="list">
                  {selectedResolved.map((blocker) => {
                    const closure = closureFor(selectedState, blocker.blocker_id);
                    return (
                      <li key={blocker.blocker_id}>
                        <strong>{BLOCKER_KIND_LABELS[blocker.kind] ?? blocker.kind}</strong> ·{' '}
                        {closure ? EVIDENCE_SOURCE_LABELS[closure.resolved_by] : '已解除'}
                        <div>{blocker.description}</div>
                        {closure ? (
                          <div className="muted">
                            {closure.owner} · {closure.created_at}
                            {closure.run_id ? ` · 运行 ${shortId(closure.run_id)}` : ''}
                            {closure.note ? ` · ${closure.note}` : ''}
                          </div>
                        ) : null}
                        <button
                          type="button"
                          className="button button--small"
                          onClick={() =>
                            void reopenBlockerClosure(selectedTask, blocker.blocker_id)
                          }
                        >
                          撤销解除
                        </button>
                      </li>
                    );
                  })}
                </ul>
              ) : null}
              {closeMessage ? <p className="notice notice--info">{closeMessage}</p> : null}

              <h3>记录人工决策</h3>
              <div className="filter-bar">
                <label>
                  决定
                  <select
                    aria-label="决定"
                    value={decision}
                    onChange={(event) => {
                      const next = event.target.value as DecisionOutcome;
                      setDecision(next);
                      setDecisionStatus(next === 'rejected' ? 'not_applicable' : 'not_started');
                    }}
                  >
                    <option value="accepted">接受</option>
                    <option value="rejected">拒绝</option>
                  </select>
                </label>
                <label>
                  状态
                  <select
                    aria-label="决策后的任务状态"
                    value={decisionStatus}
                    onChange={(event) => setDecisionStatus(event.target.value as TaskStatus)}
                  >
                    <option value="not_started">未开始（not_started）</option>
                    <option value="blocked">阻塞（blocked）</option>
                    <option value="in_progress">进行中（in_progress）</option>
                    <option value="done">已完成（done，仅人工标记）</option>
                    <option value="not_applicable">不适用（not_applicable）</option>
                  </select>
                </label>
                <label>
                  负责人
                  <input
                    aria-label="决策负责人"
                    value={decisionOwner}
                    onChange={(event) => setDecisionOwner(event.target.value)}
                    placeholder="例如 alice"
                  />
                </label>
                <label>
                  理由
                  <input
                    aria-label="决策理由"
                    value={decisionReason}
                    onChange={(event) => setDecisionReason(event.target.value)}
                    placeholder="至少 3 个字符"
                  />
                </label>
                <button
                  type="button"
                  className="button button--primary"
                  disabled={deciding}
                  onClick={() => void submitDecision()}
                >
                  {deciding ? '保存中…' : '保存决策'}
                </button>
              </div>
              {decisionMessage ? <p className="notice notice--info">{decisionMessage}</p> : null}
              <p className="muted">
                计划版本 {planPage.plan_version}；决策按项目、版本和任务 ID 持久化。
              </p>
            </section>
          ) : null}

          {planSnapshot ? (
            <section className="panel">
              <h2 className="panel__title">影响范围图</h2>
              <p className="panel__note">
                由已发现资产的 component/library/protocol/source
                线索和任务节点组成；边不证明组件实际调用了该算法。
              </p>
              <ImpactGraphCanvas graph={planSnapshot.plan.impact_graph} />
            </section>
          ) : null}
        </>
      ) : null}
    </div>
  );
}
