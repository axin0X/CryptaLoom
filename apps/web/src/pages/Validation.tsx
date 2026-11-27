import { useCallback, useMemo, useState } from 'react';
import { api } from '../api';
import { Pagination } from '../components/Pagination';
import { EmptyBlock, ErrorBlock, LoadingBlock } from '../components/StateBlock';
import { useAsync } from '../hooks/useAsync';
import { useOptionalProjectScope } from '../project-scope-context';
import type {
  ScanComparison,
  ScanPage,
  ToolCapability,
  ValidationPlanView,
  ValidationRunRecord,
  ValidationStatus,
  ValidationTaskDetail,
  ValidationTaskView,
} from '../types';

const STATUS_LABELS: Record<ValidationStatus, string> = {
  not_started: '未开始',
  running: '运行中',
  passed: '测试通过',
  failed: '失败',
  partial: '部分证据',
  not_applicable: '不适用',
};

const STATUS_CLASS: Record<ValidationStatus, string> = {
  not_started: 'badge badge--queued',
  running: 'badge badge--running',
  passed: 'badge badge--completed',
  failed: 'badge badge--failed',
  partial: 'badge badge--partial',
  not_applicable: 'badge badge--queued',
};

const TEST_LABELS: Record<string, string> = {
  signature: '签名 / 验签',
  encryption: '加密 / 解密',
  kem: 'KEM 封装 / 解封装',
  protocol_handshake: 'TLS 握手',
};

const ADAPTER_LABELS: Record<string, string> = {
  auto: '自动选择',
  openssl: 'OpenSSL',
  gmssl: 'GmSSL',
  tongsuo: 'Tongsuo',
  liboqs: 'liboqs-python',
};

const TASK_PAGE_SIZE = 50;

function initialProject(): string {
  const query = window.location.hash.split('?')[1] ?? '';
  return new URLSearchParams(query).get('project') ?? '';
}

function errorMessage(error: unknown): string {
  return error instanceof Error ? error.message : String(error);
}

function shortId(value: string): string {
  return value.length > 22 ? `${value.slice(0, 14)}…${value.slice(-6)}` : value;
}

function formatShortTime(value: string): string {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString();
}

function StatusBadge({ status }: { status: ValidationStatus }) {
  return (
    <span className={STATUS_CLASS[status]} title={status}>
      {STATUS_LABELS[status]}
    </span>
  );
}

function ToolCard({ tool }: { tool: ToolCapability }) {
  return (
    <div className="migration-target">
      <div className="panel__header">
        <h4>{tool.display_name}</h4>
        <span
          className={tool.status === 'available' ? 'badge badge--completed' : 'badge badge--failed'}
        >
          {tool.status}
        </span>
      </div>
      <p>
        <span className="muted">版本</span> <strong>{tool.version ?? '未检测到'}</strong>
        <br />
        <span className="muted">路径</span> <span className="mono">{tool.executable ?? '—'}</span>
      </p>
      <p className="muted">
        支持用例：
        {tool.supported_tests.length
          ? tool.supported_tests.map((item) => TEST_LABELS[item] ?? item).join('、')
          : '无'}
      </p>
      {tool.signature_algorithms.length ? (
        <p className="muted">签名算法：{tool.signature_algorithms.join('、')}</p>
      ) : null}
      {tool.kem_algorithms.length ? (
        <p className="muted">KEM 算法：{tool.kem_algorithms.join('、')}</p>
      ) : null}
      {tool.limitations.length ? (
        <p className="notice notice--warning">{tool.limitations.join('；')}</p>
      ) : null}
    </div>
  );
}

function ScopeBlock({ covered, notCovered }: { covered: string[]; notCovered: string[] }) {
  return (
    <div>
      <h4>测试覆盖</h4>
      {covered.length ? (
        <ul className="list">
          {covered.map((item) => (
            <li key={item}>{item}</li>
          ))}
        </ul>
      ) : (
        <p className="muted">未记录覆盖用例。</p>
      )}
      <h4>未覆盖 / 限制</h4>
      <ul className="list">
        {notCovered.length ? (
          notCovered.map((item) => <li key={item}>{item}</li>)
        ) : (
          <li>未记录额外限制；仍不代表全系统安全。</li>
        )}
      </ul>
    </div>
  );
}

function AssetRefList({
  title,
  refs,
}: {
  readonly title: string;
  readonly refs: ScanComparison['remaining'];
}) {
  if (refs.length === 0) {
    return <p className="muted">{title}：无</p>;
  }
  return (
    <div>
      <h4>{title}</h4>
      <ul className="list">
        {refs.map((ref) => (
          <li key={ref.asset_id}>
            <span className="mono">{ref.algorithm_id}</span> · {ref.usage_type} ·{' '}
            {ref.paths.length > 0 ? ref.paths.join('、') : '无路径'}
          </li>
        ))}
      </ul>
    </div>
  );
}

function ComparisonResult({ comparison }: { readonly comparison: ScanComparison }) {
  return (
    <div className="notice notice--info" aria-labelledby="comparison-heading">
      <h3 id="comparison-heading" className="notice__title">
        比较结果 · {comparison.before_scan_id} → {comparison.after_scan_id}
      </h3>
      <dl className="facts">
        <dt>扫描状态</dt>
        <dd>
          {comparison.before_status} → {comparison.after_status}
        </dd>
        <dt>覆盖完整</dt>
        <dd>{comparison.coverage_complete ? '是（after 为 completed）' : '否'}</dd>
        <dt>计算时间</dt>
        <dd>{formatShortTime(comparison.computed_at)}</dd>
      </dl>
      <div className="cards">
        {[
          ['已迁移候选', comparison.migrated.length],
          ['仍存在', comparison.remaining.length],
          ['未覆盖', comparison.uncovered.length],
          ['新增', comparison.new.length],
          ['消失/未观察到', comparison.removed.length],
        ].map(([label, count]) => (
          <div className="metric" key={String(label)}>
            <span className="metric__label">{label}</span>
            <span className="metric__value">{count}</span>
          </div>
        ))}
      </div>
      {comparison.migrated.length > 0 ? (
        <div className="table-scroll">
          <table className="table table--compact">
            <thead>
              <tr>
                <th>源算法</th>
                <th>目标算法</th>
                <th>用途</th>
                <th>共享路径</th>
              </tr>
            </thead>
            <tbody>
              {comparison.migrated.map((pair) => (
                <tr key={`${pair.source.asset_id}:${pair.target.asset_id}`}>
                  <td>{pair.source.algorithm_id}</td>
                  <td>{pair.target.algorithm_id}</td>
                  <td>{pair.source.usage_type}</td>
                  <td className="mono cell__path">{pair.shared_paths.join('、')}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}
      <div className="migration-split">
        <AssetRefList title="仍存在" refs={comparison.remaining} />
        <AssetRefList title="未覆盖" refs={comparison.uncovered} />
        <AssetRefList title="新增" refs={comparison.new} />
        <AssetRefList title="消失/未观察到" refs={comparison.removed} />
      </div>
      {comparison.limitations.length > 0 ? (
        <>
          <h4>比较限制</h4>
          <ul className="list">
            {comparison.limitations.map((item) => (
              <li key={item}>{item}</li>
            ))}
          </ul>
        </>
      ) : null}
    </div>
  );
}

function RunBlock({ run }: { run: ValidationRunRecord }) {
  return (
    <section className="panel" aria-label="验证运行证据">
      <div className="panel__header">
        <div>
          <h2 className="panel__title">最近一次运行</h2>
          <p className="panel__note">
            {run.run_id} · {ADAPTER_LABELS[run.adapter_id] ?? run.adapter_id} · {run.template_id}
          </p>
        </div>
        <div className="button-row">
          <StatusBadge status={run.status} />
          <StatusBadge status={run.evidence_status} />
        </div>
      </div>

      <p className="notice notice--info">
        状态表示<strong>本次记录环境与所列用例</strong>的结果；证据状态单独表示迁移证据。
        单次测试通过不等于全系统安全。
      </p>
      <div className="cards">
        <div className="metric">
          <span className="metric__label">输入版本</span>
          <span className="metric__value metric__value--na">
            {run.input?.input_revision ?? '—'}
          </span>
          <span className="metric__hint">
            {run.input
              ? `${run.input.message_length} bytes · ${shortId(run.input.message_digest)}`
              : '无输入'}
          </span>
        </div>
        <div className="metric">
          <span className="metric__label">检查项</span>
          <span className="metric__value">
            {run.checks.filter((check) => check.passed).length}/{run.checks.length}
          </span>
          <span className="metric__hint">通过 / 总数</span>
        </div>
        <div className="metric">
          <span className="metric__label">外部命令</span>
          <span className="metric__value">{run.commands.length}</span>
          <span className="metric__hint">退出码与日志摘要已保存</span>
        </div>
        <div className="metric">
          <span className="metric__label">迁移差异</span>
          <span className="metric__value metric__value--na">
            {run.comparison ? (run.comparison.coverage_complete ? '完整' : '不完整') : '未提供'}
          </span>
          <span className="metric__hint">
            {run.comparison
              ? Object.entries(run.comparison.counts)
                  .map(([name, count]) => `${name} ${count}`)
                  .join(' · ')
              : '没有 before/after 扫描'}
          </span>
        </div>
      </div>

      <p>
        <strong>结果：</strong>
        {run.result_summary}
      </p>
      {run.error ? <p className="notice notice--warning">错误：{run.error}</p> : null}

      {run.commands.length ? (
        <>
          <h4>执行命令</h4>
          <div className="table-scroll">
            <table className="table table--compact">
              <thead>
                <tr>
                  <th>用途</th>
                  <th>argv（已脱敏）</th>
                  <th>退出码</th>
                  <th>结果</th>
                  <th>输出摘要</th>
                </tr>
              </thead>
              <tbody>
                {run.commands.map((command, index) => (
                  <tr key={`${command.purpose}-${String(index)}`}>
                    <td>{command.purpose}</td>
                    <td className="mono">{command.argv.join(' ')}</td>
                    <td>{command.exit_code ?? '—'}</td>
                    <td>{command.outcome}</td>
                    <td>
                      {command.stdout_summary || command.stderr_summary || '—'}
                      <br />
                      <span className="muted mono">
                        {command.stdout_digest ? shortId(command.stdout_digest) : '—'}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      ) : null}

      {run.checks.length ? (
        <>
          <h4>检查项</h4>
          <div className="table-scroll">
            <table className="table table--compact">
              <thead>
                <tr>
                  <th>检查</th>
                  <th>结果</th>
                  <th>观察值</th>
                </tr>
              </thead>
              <tbody>
                {run.checks.map((check) => (
                  <tr key={check.check_id}>
                    <td>{check.description}</td>
                    <td>
                      <span
                        className={check.passed ? 'badge badge--completed' : 'badge badge--failed'}
                      >
                        {check.passed ? '通过' : '失败'}
                      </span>
                    </td>
                    <td>{check.observed}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      ) : null}

      <ScopeBlock covered={run.scope.covered_cases} notCovered={run.scope.not_covered} />

      {run.comparison ? (
        <>
          <h4>扫描差异限制</h4>
          <ul className="list">
            {run.comparison.limitations.map((item) => (
              <li key={item}>{item}</li>
            ))}
          </ul>
        </>
      ) : null}

      <h4>运行限制</h4>
      <ul className="list">
        {run.limitations.map((item) => (
          <li key={item}>{item}</li>
        ))}
      </ul>
      <p className="muted mono">log digest {run.log_digest}</p>
    </section>
  );
}

export function Validation() {
  const scope = useOptionalProjectScope();
  const scopedProjects = scope?.projects;
  const projects = useAsync(
    useCallback(
      () => (scopedProjects ? Promise.resolve(scopedProjects) : api.projects.list()),
      [scopedProjects],
    ),
  );
  const [projectId, setProjectId] = useState(initialProject);
  const [planVersion, setPlanVersion] = useState('1');
  const [query, setQuery] = useState<{ projectId: string; planVersion: number } | null>(null);
  const [selectedTask, setSelectedTask] = useState<ValidationTaskView | null>(null);
  const [detail, setDetail] = useState<ValidationTaskDetail | null>(null);
  const [lastRun, setLastRun] = useState<ValidationRunRecord | null>(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [runError, setRunError] = useState<string | null>(null);
  const [toolsMessage, setToolsMessage] = useState<string | null>(null);
  const [adapter, setAdapter] = useState<'auto' | 'openssl' | 'gmssl' | 'tongsuo' | 'liboqs'>(
    'auto',
  );
  const [beforeScan, setBeforeScan] = useState('');
  const [afterScan, setAfterScan] = useState('');
  const [authorizeNetwork, setAuthorizeNetwork] = useState(false);
  const [networkHost, setNetworkHost] = useState('');
  const [networkPort, setNetworkPort] = useState('443');
  const [serverName, setServerName] = useState('');
  const [taskSearch, setTaskSearch] = useState('');
  const [taskTestStatus, setTaskTestStatus] = useState('');
  const [taskEvidenceStatus, setTaskEvidenceStatus] = useState('');
  const [taskPage, setTaskPage] = useState(1);
  const [compareBefore, setCompareBefore] = useState('');
  const [compareAfter, setCompareAfter] = useState('');
  const [comparison, setComparison] = useState<ScanComparison | null>(null);
  const [comparisonError, setComparisonError] = useState<string | null>(null);
  const [compareBusy, setCompareBusy] = useState(false);

  const effectiveProjectId =
    scope?.selectedProjectId || '' || projectId || projects.data?.[0]?.project_id || '';
  const queryIsCurrent = query?.projectId === effectiveProjectId;

  const planLoader = useCallback(
    () =>
      query === null
        ? Promise.resolve<ValidationPlanView | null>(null)
        : api.validation.plan(query.projectId, query.planVersion),
    [query],
  );
  const planState = useAsync(planLoader);
  const plan = planState.data;
  const scanLoader = useCallback(
    () =>
      query === null
        ? Promise.resolve<ScanPage | null>(null)
        : api.scans.page(query.projectId, 100, 0),
    [query],
  );
  const scanPageState = useAsync(scanLoader);
  const scanOptions = scanPageState.data?.items ?? [];
  const filteredTasks = useMemo(() => {
    const text = taskSearch.trim().toLowerCase();
    return (plan?.tasks ?? []).filter((task) => {
      if (taskTestStatus && task.status !== taskTestStatus) return false;
      if (taskEvidenceStatus && task.evidence_status !== taskEvidenceStatus) return false;
      if (!text) return true;
      const haystack = [
        task.plan_task_id,
        task.validation_task_id,
        task.plan_task_kind,
        task.template_id,
        task.plan_target,
        task.target?.target_family ?? '',
        task.target?.parameter_set ?? '',
        task.reason ?? '',
      ]
        .join(' ')
        .toLowerCase();
      return haystack.includes(text);
    });
  }, [plan, taskSearch, taskTestStatus, taskEvidenceStatus]);
  const visibleTasks = filteredTasks.slice(
    (taskPage - 1) * TASK_PAGE_SIZE,
    taskPage * TASK_PAGE_SIZE,
  );

  const loadPlan = () => {
    const version = Number.parseInt(planVersion, 10);
    if (!effectiveProjectId) {
      setMessage('请先选择项目。');
      return;
    }
    if (!Number.isInteger(version) || version < 1) {
      setMessage('计划版本必须是正整数。');
      return;
    }
    setMessage(null);
    setSelectedTask(null);
    setDetail(null);
    setLastRun(null);
    setTaskSearch('');
    setTaskTestStatus('');
    setTaskEvidenceStatus('');
    setTaskPage(1);
    setComparison(null);
    setComparisonError(null);
    setCompareBefore('');
    setCompareAfter('');
    setQuery({ projectId: effectiveProjectId, planVersion: version });
  };

  const selectTask = async (task: ValidationTaskView) => {
    if (query === null) return;
    setSelectedTask(task);
    setDetail(null);
    setLastRun(null);
    setRunError(null);
    try {
      setBusy(true);
      const loaded = await api.validation.task(
        query.projectId,
        query.planVersion,
        task.validation_task_id,
      );
      setDetail(loaded);
    } catch (error) {
      setRunError(errorMessage(error));
    } finally {
      setBusy(false);
    }
  };

  const refreshTools = async () => {
    setBusy(true);
    setToolsMessage(null);
    try {
      const tools = await api.validation.tools(true);
      const summary = tools.map((tool) => `${tool.display_name}: ${tool.status}`).join('；');
      setToolsMessage(`工具探测已刷新：${summary}`);
      planState.reload();
    } catch (error) {
      setToolsMessage(`工具刷新失败：${errorMessage(error)}`);
    } finally {
      setBusy(false);
    }
  };

  const compareScans = async () => {
    if (query === null) return;
    if (!compareBefore || !compareAfter) {
      setComparisonError('请选择 before 和 after 两次扫描。');
      return;
    }
    if (compareBefore === compareAfter) {
      setComparisonError('before 和 after 不能是同一扫描。');
      return;
    }
    setCompareBusy(true);
    setComparisonError(null);
    setComparison(null);
    try {
      const result = await api.projects.compare(
        query.projectId,
        compareBefore,
        compareAfter,
        query.planVersion,
      );
      setComparison(result);
    } catch (error) {
      setComparisonError(errorMessage(error));
    } finally {
      setCompareBusy(false);
    }
  };

  const runSelected = async () => {
    if (query === null || selectedTask === null) return;
    if ((beforeScan && !afterScan) || (!beforeScan && afterScan)) {
      setRunError('before/after 扫描 ID 必须同时提供或同时留空。');
      return;
    }
    const handshake = selectedTask.test_type === 'protocol_handshake';
    if (authorizeNetwork && !handshake) {
      setRunError('只有协议握手任务可以授权网络目标。');
      return;
    }
    if (authorizeNetwork && (!networkHost.trim() || !Number.isInteger(Number(networkPort)))) {
      setRunError('授权网络目标必须填写 host 和有效端口。');
      return;
    }
    setBusy(true);
    setRunError(null);
    setMessage(null);
    try {
      const body = {
        adapter,
        before_scan_id: beforeScan.trim() || null,
        after_scan_id: afterScan.trim() || null,
        refresh_tools: true,
        network_authorized: authorizeNetwork && handshake,
        network_host: authorizeNetwork && handshake ? networkHost.trim() : null,
        network_port: authorizeNetwork && handshake ? Number(networkPort) : null,
        network_server_name:
          authorizeNetwork && handshake && serverName.trim() ? serverName.trim() : null,
      };
      const run = await api.validation.run(
        query.projectId,
        query.planVersion,
        selectedTask.validation_task_id,
        body,
      );
      setLastRun(run);
      setMessage('验证运行已保存；迁移证据据此更新，人工决策不会直接变为完成。');
      planState.reload();
      const loaded = await api.validation.task(
        query.projectId,
        query.planVersion,
        selectedTask.validation_task_id,
      );
      setDetail(loaded);
    } catch (error) {
      setRunError(errorMessage(error));
    } finally {
      setBusy(false);
    }
  };

  const projectName = projects.data?.find((project) => project.project_id === projectId)?.name;

  return (
    <div className="page">
      <header className="page__header">
        <div className="page__heading">
          <span className="page__eyebrow">VALIDATION EVIDENCE</span>
          <h1 className="page__title">迁移验证</h1>
          <p className="page__subtitle">
            功能测试、外部工具能力与迁移前后扫描差异组成的验证证据；每次运行都保留环境与命令记录，
            验证结果不回写迁移计划任务。
          </p>
        </div>
        <span className="badge badge--queued">证据驱动</span>
      </header>

      <section className="panel">
        <div className="panel__header">
          <div>
            <h2 className="panel__title">迁移验证证据</h2>
            <p className="panel__note">
              功能测试 + 外部工具能力 +
              前后扫描差异；每次运行保存环境、命令、退出码、日志摘要与测试范围。
            </p>
          </div>
        </div>
        <p className="notice notice--warning">
          验证只覆盖记录的工具版本、环境和明确列出的用例，不构成全系统安全或合规结论。
          外部工具缺失会降级为 not_applicable；协议握手只在用户显式授权时才连接目标。
          测试通过只更新证据状态，不把迁移任务直接标成完成。
        </p>

        <div className="filter-bar">
          <label>
            项目
            <select
              aria-label="验证项目"
              value={effectiveProjectId}
              onChange={(event) => {
                setProjectId(event.target.value);
                scope?.selectProject(event.target.value);
                setQuery(null);
                setSelectedTask(null);
                setDetail(null);
                setLastRun(null);
              }}
            >
              <option value="">请选择</option>
              {projects.data?.map((project) => (
                <option value={project.project_id} key={project.project_id}>
                  {project.name}
                </option>
              ))}
            </select>
          </label>
          <label>
            计划版本
            <input
              aria-label="验证计划版本"
              value={planVersion}
              onChange={(event) => setPlanVersion(event.target.value)}
              inputMode="numeric"
            />
          </label>
          <button type="button" className="button" onClick={loadPlan} disabled={busy}>
            加载验证计划
          </button>
          <button
            type="button"
            className="button button--small"
            onClick={() => void refreshTools()}
            disabled={busy}
          >
            刷新工具探测
          </button>
          {query ? (
            <a
              className="button button--small"
              href={api.validation.reportUrl(query.projectId, query.planVersion)}
              target="_blank"
              rel="noreferrer"
            >
              JSON 验证报告
            </a>
          ) : null}
        </div>

        {projects.loading ? <LoadingBlock /> : null}
        {projects.error ? <ErrorBlock message={projects.error} /> : null}
        {!projects.loading && projects.data?.length === 0 ? (
          <EmptyBlock>还没有项目。请先在“项目”页面添加并扫描。</EmptyBlock>
        ) : null}
        {message ? <p className="notice notice--info">{message}</p> : null}
        {toolsMessage ? <p className="notice notice--info">{toolsMessage}</p> : null}
      </section>

      {planState.loading ? <LoadingBlock /> : null}
      {planState.error ? <ErrorBlock message={planState.error} /> : null}
      {query && !queryIsCurrent ? (
        <p className="notice notice--warning">
          当前项目已切换，下面展示的验证结果属于上一个项目。请重新加载验证计划。
        </p>
      ) : null}

      {plan && queryIsCurrent ? (
        <>
          <section className="cards" aria-label="验证计划摘要">
            <div className="metric">
              <span className="metric__label">验证任务</span>
              <span className="metric__value">{plan.summary.total}</span>
              <span className="metric__hint">
                {projectName ?? plan.project_id} · 计划 v{plan.plan_version}
              </span>
            </div>
            <div className="metric">
              <span className="metric__label">测试状态</span>
              <span className="metric__value metric__value--na">
                {STATUS_LABELS.passed} {plan.summary.status_counts.passed ?? 0}
              </span>
              <span className="metric__hint">
                失败 {plan.summary.status_counts.failed ?? 0} · 部分{' '}
                {plan.summary.status_counts.partial ?? 0}
              </span>
            </div>
            <div className="metric">
              <span className="metric__label">证据状态</span>
              <span className="metric__value metric__value--na">
                passed {plan.summary.evidence_counts.passed ?? 0}
              </span>
              <span className="metric__hint">
                部分 {plan.summary.evidence_counts.partial ?? 0} · 不适用{' '}
                {plan.summary.evidence_counts.not_applicable ?? 0}
              </span>
            </div>
            <div className="metric">
              <span className="metric__label">可用外部工具</span>
              <span className="metric__value">
                {plan.tools.filter((tool) => tool.status === 'available').length}/
                {plan.tools.length}
              </span>
              <span className="metric__hint">缺失工具不会伪造测试结果</span>
            </div>
          </section>

          <section className="panel">
            <h2 className="panel__title">工具能力</h2>
            <div className="migration-split">
              {plan.tools.map((tool) => (
                <ToolCard tool={tool} key={tool.adapter_id} />
              ))}
            </div>
            <p className="muted">
              检测时间 {plan.generated_at}
              ；能力来自版本与算法/帮助探测，实际用例仍可能因构建差异失败。
            </p>
          </section>

          <section className="panel">
            <h2 className="panel__title">验证计划范围</h2>
            <ScopeBlock covered={plan.scope.covered_cases} notCovered={plan.scope.not_covered} />
            <h4>计划限制</h4>
            <ul className="list">
              {plan.limitations.map((item) => (
                <li key={item}>{item}</li>
              ))}
            </ul>
          </section>

          <section className="panel">
            <div className="panel__header">
              <div>
                <h2 className="panel__title">验证任务</h2>
                <p className="panel__note">
                  共 {plan.summary.total} 个；状态来自持久化运行记录，不是人工点击。当前筛选
                  {filteredTasks.length} 个。
                </p>
              </div>
            </div>
            <div className="filter-bar filter-bar--secondary">
              <label>
                搜索任务
                <input
                  aria-label="搜索验证任务"
                  value={taskSearch}
                  onChange={(event) => {
                    setTaskSearch(event.target.value);
                    setTaskPage(1);
                  }}
                  placeholder="任务 ID、模板、目标或原因"
                  autoComplete="off"
                  spellCheck={false}
                />
              </label>
              <label>
                测试状态
                <select
                  aria-label="筛选测试状态"
                  value={taskTestStatus}
                  onChange={(event) => {
                    setTaskTestStatus(event.target.value);
                    setTaskPage(1);
                  }}
                >
                  <option value="">全部</option>
                  {Object.entries(STATUS_LABELS).map(([value, label]) => (
                    <option value={value} key={value}>
                      {label}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                证据状态
                <select
                  aria-label="筛选证据状态"
                  value={taskEvidenceStatus}
                  onChange={(event) => {
                    setTaskEvidenceStatus(event.target.value);
                    setTaskPage(1);
                  }}
                >
                  <option value="">全部</option>
                  {Object.entries(STATUS_LABELS).map(([value, label]) => (
                    <option value={value} key={value}>
                      {label}
                    </option>
                  ))}
                </select>
              </label>
              <button
                type="button"
                className="button button--small"
                onClick={() => {
                  setTaskSearch('');
                  setTaskTestStatus('');
                  setTaskEvidenceStatus('');
                  setTaskPage(1);
                }}
              >
                清除筛选
              </button>
            </div>
            {filteredTasks.length === 0 ? (
              <EmptyBlock>没有符合筛选条件的验证任务。</EmptyBlock>
            ) : (
              <>
                <Pagination
                  offset={(taskPage - 1) * TASK_PAGE_SIZE}
                  limit={TASK_PAGE_SIZE}
                  total={filteredTasks.length}
                  onChange={(offset) => setTaskPage(Math.floor(offset / TASK_PAGE_SIZE) + 1)}
                  label="验证任务分页"
                />
                <div className="table-scroll">
                  <table className="table table--compact">
                    <thead>
                      <tr>
                        <th>任务</th>
                        <th>用例</th>
                        <th>目标</th>
                        <th>测试状态</th>
                        <th>证据状态</th>
                        <th>运行</th>
                        <th />
                      </tr>
                    </thead>
                    <tbody>
                      {visibleTasks.map((task) => (
                        <tr key={task.validation_task_id}>
                          <td>
                            <strong>{task.plan_task_kind}</strong>
                            <br />
                            <span className="muted mono">{shortId(task.plan_task_id)}</span>
                            <br />
                            <span className="muted mono">{task.template_id}</span>
                          </td>
                          <td>
                            {task.test_type
                              ? (TEST_LABELS[task.test_type] ?? task.test_type)
                              : '无适用模板'}
                          </td>
                          <td>
                            {task.target
                              ? `${task.target.target_family} / ${task.target.parameter_set}`
                              : (task.reason ?? '—')}
                          </td>
                          <td>
                            <StatusBadge status={task.status} />
                          </td>
                          <td>
                            <StatusBadge status={task.evidence_status} />
                          </td>
                          <td>{task.run_count}</td>
                          <td>
                            <button
                              type="button"
                              className="button button--small"
                              onClick={() => void selectTask(task)}
                              disabled={busy}
                            >
                              选择 / 查看
                            </button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                <Pagination
                  offset={(taskPage - 1) * TASK_PAGE_SIZE}
                  limit={TASK_PAGE_SIZE}
                  total={filteredTasks.length}
                  onChange={(offset) => setTaskPage(Math.floor(offset / TASK_PAGE_SIZE) + 1)}
                  label="验证任务分页（底部）"
                />
              </>
            )}
          </section>

          <section className="panel">
            <div className="panel__header">
              <div>
                <h2 className="panel__title">跨扫描比较</h2>
                <p className="panel__note">
                  对比同一项目的两次扫描资产快照；migrated 只表示同一路径上算法发生变化，
                  不证明操作者完成了迁移。
                </p>
              </div>
            </div>
            <div className="filter-bar filter-bar--secondary">
              <label>
                before 扫描
                <select
                  aria-label="比较的 before 扫描"
                  value={compareBefore}
                  onChange={(event) => setCompareBefore(event.target.value)}
                >
                  <option value="">请选择</option>
                  {scanOptions.map((scan) => (
                    <option value={scan.scan_id} key={scan.scan_id}>
                      {scan.scan_id.slice(0, 22)} · {scan.status} ·{' '}
                      {formatShortTime(scan.started_at)}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                after 扫描
                <select
                  aria-label="比较的 after 扫描"
                  value={compareAfter}
                  onChange={(event) => setCompareAfter(event.target.value)}
                >
                  <option value="">请选择</option>
                  {scanOptions.map((scan) => (
                    <option value={scan.scan_id} key={scan.scan_id}>
                      {scan.scan_id.slice(0, 22)} · {scan.status} ·{' '}
                      {formatShortTime(scan.started_at)}
                    </option>
                  ))}
                </select>
              </label>
              <button
                type="button"
                className="button button--primary-soft"
                onClick={() => void compareScans()}
                disabled={compareBusy}
              >
                {compareBusy ? '比较中…' : '比较资产差异'}
              </button>
              {scanPageState.error ? (
                <span className="form__hint">扫描记录读取失败：{scanPageState.error}</span>
              ) : null}
            </div>
            {comparisonError ? <ErrorBlock message={comparisonError} /> : null}
            {comparison ? <ComparisonResult comparison={comparison} /> : null}
          </section>

          {selectedTask ? (
            <section className="panel" aria-label="运行验证任务">
              <div className="panel__header">
                <div>
                  <h2 className="panel__title">运行验证</h2>
                  <p className="panel__note">
                    {selectedTask.plan_task_kind} · {selectedTask.template_id} ·{' '}
                    {shortId(selectedTask.validation_task_id)}
                  </p>
                </div>
              </div>
              <div className="filter-bar filter-bar--secondary">
                <label>
                  适配器
                  <select
                    aria-label="验证适配器"
                    value={adapter}
                    onChange={(event) => setAdapter(event.target.value as typeof adapter)}
                  >
                    {Object.entries(ADAPTER_LABELS).map(([value, label]) => (
                      <option value={value} key={value}>
                        {label}
                      </option>
                    ))}
                  </select>
                </label>
                <label>
                  before 扫描 ID
                  <input
                    aria-label="迁移前扫描 ID"
                    value={beforeScan}
                    onChange={(event) => setBeforeScan(event.target.value)}
                    placeholder="可选；与 after 同时提供"
                  />
                </label>
                <label>
                  after 扫描 ID
                  <input
                    aria-label="迁移后扫描 ID"
                    value={afterScan}
                    onChange={(event) => setAfterScan(event.target.value)}
                    placeholder="可选；与 before 同时提供"
                  />
                </label>
              </div>

              {selectedTask.test_type === 'protocol_handshake' ? (
                <div className="notice notice--warning">
                  <label>
                    <input
                      type="checkbox"
                      checked={authorizeNetwork}
                      onChange={(event) => setAuthorizeNetwork(event.target.checked)}
                    />{' '}
                    我明确授权本次 TLS 握手连接下列目标
                  </label>
                  <div className="filter-bar filter-bar--secondary">
                    <label>
                      Host
                      <input
                        aria-label="授权网络主机"
                        value={networkHost}
                        onChange={(event) => setNetworkHost(event.target.value)}
                        placeholder="IP 或主机名"
                        disabled={!authorizeNetwork}
                      />
                    </label>
                    <label>
                      Port
                      <input
                        aria-label="授权网络端口"
                        value={networkPort}
                        onChange={(event) => setNetworkPort(event.target.value)}
                        inputMode="numeric"
                        disabled={!authorizeNetwork}
                      />
                    </label>
                    <label>
                      SNI
                      <input
                        aria-label="TLS SNI"
                        value={serverName}
                        onChange={(event) => setServerName(event.target.value)}
                        placeholder="可选"
                        disabled={!authorizeNetwork}
                      />
                    </label>
                  </div>
                  <p className="muted">
                    不勾选或未填写 host/port 时不会发起任何网络连接；未授权目标只会得到
                    not_applicable。
                  </p>
                </div>
              ) : null}

              <div className="button-row">
                <button
                  type="button"
                  className="button button--primary"
                  onClick={() => void runSelected()}
                  disabled={busy}
                >
                  {busy ? '执行中…' : '运行并保存证据'}
                </button>
              </div>
              {runError ? <ErrorBlock message={runError} /> : null}
              <p className="muted">
                运行会重新探测工具；命令使用固定 argv、shell=False、超时和输出摘要。
                临时路径与密码在持久化前脱敏。
              </p>
            </section>
          ) : null}

          {detail ? (
            <section className="panel">
              <h2 className="panel__title">任务历史</h2>
              <p className="muted">
                已保存 {detail.runs.length} 次运行；最新运行 {detail.task.latest_run_id ?? '—'}。
              </p>
              {detail.runs.length ? (
                <ul className="list">
                  {detail.runs.map((run) => (
                    <li key={run.run_id}>
                      <span className="mono">{shortId(run.run_id)}</span> · {run.status} / 证据{' '}
                      {run.evidence_status} · {run.started_at}
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="muted">尚无运行记录；状态为 not_started。</p>
              )}
            </section>
          ) : null}

          {lastRun ? <RunBlock run={lastRun} /> : null}
        </>
      ) : null}
    </div>
  );
}
