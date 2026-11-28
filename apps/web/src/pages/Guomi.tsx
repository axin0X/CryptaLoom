import { useCallback, useMemo, useRef, useState } from 'react';
import { api } from '../api';
import { EmptyBlock, ErrorBlock, LoadingBlock } from '../components/StateBlock';
import { useAsync } from '../hooks/useAsync';
import { useOptionalProjectScope } from '../project-scope-context';
import type {
  GuomiAssessment,
  GuomiContextInput,
  GuomiEvidenceCoverage,
  GuomiEvidenceReference,
  GuomiEvidenceReport,
  GuomiEvidenceRole,
  GuomiEvidenceStatus,
  GuomiImpactScope,
  GuomiStandardRole,
  GuomiStandardStatus,
} from '../types';

const PAGE_SIZE = 50;

const IMPACT_LABELS: Record<GuomiImpactScope, string> = {
  interface: '接口',
  certificate: '证书',
  protocol: '协议',
  key_management: '密钥管理',
  data_format: '数据格式',
};

const STANDARD_ROLE_LABELS: Record<GuomiStandardRole, string> = {
  requirements: '基本要求',
  testing: '测评要求',
  process: '过程与管理',
  protocol: '协议',
  algorithm: '算法',
  certificate: '证书',
};

const STANDARD_STATUS_LABELS: Record<GuomiStandardStatus, string> = {
  current: '现行',
  superseded: '被替代',
  draft: '草案',
  withdrawn: '废止',
};

const EVIDENCE_STATUS_LABELS: Record<GuomiEvidenceStatus, string> = {
  evidence_observed: '已观察到证据',
  no_evidence_in_scope: '范围内无证据',
  manual_review: '需人工复核',
  not_assessable: '不可评估',
};

const EVIDENCE_STATUS_CLASS: Record<GuomiEvidenceStatus, string> = {
  evidence_observed: 'badge badge--completed',
  no_evidence_in_scope: 'badge badge--failed',
  manual_review: 'badge badge--queued',
  not_assessable: 'badge badge--failed',
};

const COVERAGE_LABELS: Record<GuomiEvidenceCoverage, string> = {
  full: '完整',
  partial: '部分',
  none: '无',
};

const EVIDENCE_ROLE_LABELS: Record<GuomiEvidenceRole, string> = {
  direct: '直接',
  supporting: '支持',
  ambiguous: '不明确',
  traditional: '传统算法',
};

const EVIDENCE_KIND_LABELS: Record<string, string> = {
  asset: '资产',
  certificate: '证书',
  tlcp_config: 'TLCP 配置',
};

const LAYER_LABELS: Record<string, string> = {
  application_data: '应用与数据',
  network_communication: '网络通信',
  device_compute: '设备与计算',
};

const SCOPE_STATUS_LABELS: Record<'not_requested' | 'completed' | 'partial', string> = {
  not_requested: '未提供',
  completed: '已完成',
  partial: '部分完成',
};

interface Submission {
  readonly projectId: string;
  readonly context: GuomiContextInput;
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

function countBy(items: GuomiAssessment[], key: 'verdict' | 'exposure'): Array<[string, number]> {
  const counts = new Map<string, number>();
  for (const item of items) counts.set(item[key], (counts.get(item[key]) ?? 0) + 1);
  return [...counts.entries()].sort(([left], [right]) => left.localeCompare(right));
}

function EvidenceReferenceItem({ reference }: { readonly reference: GuomiEvidenceReference }) {
  return (
    <li key={`${reference.kind}-${reference.ref_id}`}>
      <span className="cell__strong">{EVIDENCE_KIND_LABELS[reference.kind] ?? reference.kind}</span>{' '}
      <span className="mono">{reference.ref_id.slice(0, 12)}…</span>
      <div className="muted">
        {EVIDENCE_ROLE_LABELS[reference.evidence_role]} · {reference.summary}
        {reference.confidence ? ` · ${reference.confidence}` : ''}
      </div>
    </li>
  );
}

function EvidenceReferences({ references }: { readonly references: GuomiEvidenceReference[] }) {
  const technical = references.filter((reference) => reference.evidence_role !== 'traditional');
  const traditional = references.filter((reference) => reference.evidence_role === 'traditional');
  if (!references.length) return '—';
  return (
    <>
      {technical.length ? (
        <ul className="list">
          {technical.map((reference) => (
            <EvidenceReferenceItem
              key={`${reference.kind}-${reference.ref_id}`}
              reference={reference}
            />
          ))}
        </ul>
      ) : (
        <p className="muted">无直接/支持性证据</p>
      )}
      {traditional.length ? (
        <details className="evidence-details">
          <summary>传统算法候选 {traditional.length} 条（不计为国密技术证据）</summary>
          <ul className="list">
            {traditional.map((reference) => (
              <EvidenceReferenceItem
                key={`${reference.kind}-${reference.ref_id}`}
                reference={reference}
              />
            ))}
          </ul>
        </details>
      ) : null}
    </>
  );
}

function EvidenceReportView({ report }: { readonly report: GuomiEvidenceReport }) {
  const observed = report.status_counts.evidence_observed ?? 0;
  const manual = report.status_counts.manual_review ?? 0;
  const noEvidence = report.status_counts.no_evidence_in_scope ?? 0;
  const notAssessable = report.status_counts.not_assessable ?? 0;
  return (
    <>
      <div className="cards" aria-label="国密控制项证据摘要">
        <div className="metric">
          <span className="metric__label">控制项</span>
          <span className="metric__value">{report.total_controls}</span>
          <span className="metric__hint">
            第 {report.context.system_level} 级 · {report.mapping_id}
          </span>
        </div>
        <div className="metric">
          <span className="metric__label">已观察到证据</span>
          <span className="metric__value">{observed}</span>
          <span className="metric__hint">含至少一条直接证据</span>
        </div>
        <div className="metric">
          <span className="metric__label">需人工复核</span>
          <span className="metric__value">{manual}</span>
          <span className="metric__hint">静态证据不能单独定性</span>
        </div>
        <div className="metric">
          <span className="metric__label">无证据 / 不可评估</span>
          <span className="metric__value">
            {noEvidence} / {notAssessable}
          </span>
          <span className="metric__hint">不等于控制项未实施</span>
        </div>
      </div>
      <p className="muted">
        范围：项目资产 {report.scope.source_asset_count} 个；证书{' '}
        {SCOPE_STATUS_LABELS[report.scope.certificate_status]}；TLCP{' '}
        {SCOPE_STATUS_LABELS[report.scope.tlcp_status]}；工具探测{' '}
        {report.scope.tools_probed ? '是' : '否'}。上下文摘要{' '}
        <span className="mono">{report.context_digest.slice(0, 19)}…</span>
      </p>
      {report.items.length === 0 ? (
        <EmptyBlock>当前级别没有映射到控制项。</EmptyBlock>
      ) : (
        <div className="table-scroll">
          <table className="table table--compact guomi-evidence-table">
            <thead>
              <tr>
                <th scope="col">控制项</th>
                <th scope="col">层面 / 条款</th>
                <th scope="col">状态</th>
                <th scope="col">覆盖</th>
                <th scope="col">证据</th>
                <th scope="col">限制与人工复核</th>
              </tr>
            </thead>
            <tbody>
              {report.items.map((item) => (
                <tr key={item.control_id}>
                  <td>
                    <strong>{item.control_id}</strong>
                    <div>{item.title}</div>
                    <div className="muted">{item.requirement}</div>
                  </td>
                  <td>
                    <div>{LAYER_LABELS[item.layer] ?? item.layer}</div>
                    <div className="muted">
                      {item.standard_id} {item.clause} · {item.level} 级 · {item.strength}
                    </div>
                  </td>
                  <td>
                    <span className={EVIDENCE_STATUS_CLASS[item.status]}>
                      {EVIDENCE_STATUS_LABELS[item.status]}
                    </span>
                    <div className="muted">{item.rationale}</div>
                    {item.not_assessable_reason ? (
                      <div className="muted">原因：{item.not_assessable_reason}</div>
                    ) : null}
                  </td>
                  <td>{COVERAGE_LABELS[item.coverage]}</td>
                  <td>
                    <EvidenceReferences references={item.evidence} />
                  </td>
                  <td>
                    <ul className="list">
                      {item.limitations.map((limitation) => (
                        <li key={limitation}>{limitation}</li>
                      ))}
                      {item.manual_review.map((message) => (
                        <li key={message} className="muted">
                          复核：{message}
                        </li>
                      ))}
                    </ul>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <p className="muted">{report.limitation}</p>
    </>
  );
}

export function Guomi() {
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
  const [submitted, setSubmitted] = useState<Submission | null>(null);
  const [page, setPage] = useState(0);
  const [protocol, setProtocol] = useState('');
  const [runtime, setRuntime] = useState<NonNullable<GuomiContextInput['target_runtime']> | null>(
    null,
  );
  const [keyConstraints, setKeyConstraints] = useState('');
  const [dataFormat, setDataFormat] = useState('');
  const [formError, setFormError] = useState('');
  const snapshotBaseline = useRef<string | null>(null);
  const [snapshotStale, setSnapshotStale] = useState(false);

  const catalogLoader = useCallback(() => api.standards.guomi(), []);
  const {
    data: catalog,
    error: catalogError,
    loading: catalogLoading,
    reload: reloadCatalog,
  } = useAsync(catalogLoader);
  const [evidenceLevel, setEvidenceLevel] = useState<3 | 4>(3);
  const [evidence, setEvidence] = useState<GuomiEvidenceReport | null>(null);
  const [evidenceError, setEvidenceError] = useState('');
  const [evidenceLoading, setEvidenceLoading] = useState(false);

  const effectiveProjectId =
    scope?.selectedProjectId || projectId || projects?.[0]?.project_id || '';
  const usingFallbackProject = Boolean(
    scope && !scope.selectedProjectId && !projectId && effectiveProjectId,
  );
  const activeSubmission =
    submitted && submitted.projectId === effectiveProjectId ? submitted : null;

  // Each page request re-runs the assessment against the live inventory. Pin
  // the first page's snapshot digest and flag it when a later page was served
  // from a different snapshot, so mixed-snapshot browsing is never silent.
  const assessmentLoader = useCallback(async () => {
    if (!activeSubmission) return null;
    const result = await api.projects.assessGuomi(
      activeSubmission.projectId,
      activeSubmission.context,
      PAGE_SIZE,
      page * PAGE_SIZE,
    );
    const digest = result.snapshot_digest;
    if (digest) {
      if (snapshotBaseline.current === null) {
        snapshotBaseline.current = digest;
      } else if (digest !== snapshotBaseline.current) {
        setSnapshotStale(true);
      }
    }
    return result;
  }, [activeSubmission, page]);
  const { data, error, loading, reload } = useAsync(assessmentLoader);

  const reloadFirstPage = () => {
    snapshotBaseline.current = null;
    setSnapshotStale(false);
    setPage(0);
    reload();
  };
  const verdicts = useMemo(
    () =>
      data?.verdict_counts
        ? Object.entries(data.verdict_counts)
        : countBy(data?.items ?? [], 'verdict'),
    [data],
  );
  const exposures = useMemo(
    () =>
      data?.exposure_counts
        ? Object.entries(data.exposure_counts)
        : countBy(data?.items ?? [], 'exposure'),
    [data],
  );

  const run = () => {
    setFormError('');
    if (!effectiveProjectId) {
      setFormError('请选择一个项目');
      return;
    }
    setSubmitted({
      projectId: effectiveProjectId,
      context: {
        deployment_protocol: protocol.trim() || null,
        target_runtime: runtime,
        key_management_constraints: splitConstraints(keyConstraints),
        data_format_constraints: splitConstraints(dataFormat),
      },
    });
    setPage(0);
    snapshotBaseline.current = null;
    setSnapshotStale(false);
  };

  const runEvidence = async () => {
    setEvidenceError('');
    if (!effectiveProjectId) {
      setEvidenceError('请先选择一个项目');
      return;
    }
    setEvidenceLoading(true);
    try {
      const report = await api.projects.assessGuomiEvidence(effectiveProjectId, evidenceLevel);
      setEvidence(report);
    } catch (error) {
      setEvidenceError(error instanceof Error ? error.message : String(error));
    } finally {
      setEvidenceLoading(false);
    }
  };

  const totalPages = Math.max(1, Math.ceil((data?.total ?? 0) / PAGE_SIZE));

  return (
    <div className="page page--wide">
      <header className="page__header">
        <div className="page__heading">
          <span className="page__eyebrow">GUOMI READINESS</span>
          <h1 className="page__title">国密适配评估</h1>
          <p className="page__subtitle">
            独立 Guomi profile：基于同一资产模型给出 SM2/SM3/SM4/SM9/ZUC/TLCP 工程候选，不混用 PQC
            结论，不认证合规，也不代表已完成替换。
          </p>
        </div>
        <span className="badge badge--queued">静态工程证据</span>
      </header>

      <form
        className="panel"
        onSubmit={(event) => {
          event.preventDefault();
          run();
        }}
      >
        <h2 className="panel__title">评估上下文（均可留空）</h2>
        <p className="panel__note">
          留空的事实不会被猜成默认值，而会进入未知项和人工复核。证书与 TLCP 配置证据通过 CLI
          显式提供，本页不发起网络探测。
        </p>
        <div className="filter-bar">
          <label>
            项目
            <select
              aria-label="Guomi 评估项目"
              value={effectiveProjectId}
              onChange={(event) => {
                setProjectId(event.target.value);
                scope?.selectProject(event.target.value);
                setSubmitted(null);
                setPage(0);
                setEvidence(null);
                setEvidenceError('');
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
            部署协议
            <input
              aria-label="Guomi 部署协议"
              value={protocol}
              onChange={(event) => setProtocol(event.target.value)}
              placeholder="例如 TLCP 1.1"
            />
          </label>
          <label>
            目标运行时
            <select
              aria-label="目标运行时"
              value={runtime ?? ''}
              onChange={(event) => {
                const value = event.target.value;
                setRuntime(
                  value ? (value as NonNullable<GuomiContextInput['target_runtime']>) : null,
                );
              }}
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
              aria-label="密钥管理约束"
              value={keyConstraints}
              onChange={(event) => setKeyConstraints(event.target.value)}
              placeholder="逗号分隔，例如 hsm-required"
            />
          </label>
          <label>
            数据格式约束
            <input
              aria-label="数据格式约束"
              value={dataFormat}
              onChange={(event) => setDataFormat(event.target.value)}
              placeholder="逗号分隔，例如 der-only"
            />
          </label>
          <button type="submit" className="button button--primary" disabled={loading}>
            {loading ? '评估中…' : '运行评估'}
          </button>
        </div>
        {usingFallbackProject ? (
          <p className="muted">未选择全局项目；本页默认使用列表中的第一个项目，可在上方切换。</p>
        ) : null}
        {formError ? <ErrorBlock message={formError} /> : null}
      </form>

      {projectsLoading ? <LoadingBlock /> : null}
      {projectsError ? <ErrorBlock message={projectsError} /> : null}
      {!projectsLoading && projects?.length === 0 ? (
        <EmptyBlock>还没有项目。请先在“项目”页面添加并扫描一个项目。</EmptyBlock>
      ) : null}

      {!activeSubmission && projects?.length ? (
        <p className="notice notice--info">
          选择项目并运行评估；结果来自独立 Guomi 规则包和当前资产快照。
        </p>
      ) : null}

      <section className="panel" aria-labelledby="guomi-evidence-title">
        <div className="panel__header">
          <div>
            <h2 className="panel__title" id="guomi-evidence-title">
              国密标准与控制项证据
            </h2>
            <p className="panel__note">
              22 条可追溯标准目录与 GB/T 39786 第三级/第四级技术控制项的只读映射。证书与 TLCP
              配置、工具探测不在 Web 上传，仍只能通过 CLI 提供。
            </p>
          </div>
          {catalog ? (
            <span className="badge badge--queued">{catalog.standards.length} 条标准</span>
          ) : null}
        </div>
        <p className="notice notice--info">
          合规声明：否。这里只记录技术证据与人工复核项，不构成 GB/T 43206 测评或密评结论；
          未观察到的证据不等于控制项未实施。
        </p>
        {catalogLoading ? <LoadingBlock /> : null}
        {catalogError ? <ErrorBlock message={catalogError} onRetry={reloadCatalog} /> : null}
        {catalog ? (
          <details className="notice notice--info">
            <summary>
              查看 {catalog.standards.length} 条标准目录（{catalog.catalog_id}{' '}
              {catalog.catalog_version}，核验于 {catalog.verification_date}）
            </summary>
            <div className="table-scroll">
              <table className="table table--compact">
                <thead>
                  <tr>
                    <th scope="col">标准编号</th>
                    <th scope="col">名称</th>
                    <th scope="col">角色</th>
                    <th scope="col">状态</th>
                    <th scope="col">生效日期</th>
                    <th scope="col">来源</th>
                  </tr>
                </thead>
                <tbody>
                  {catalog.standards.map((standard) => (
                    <tr key={standard.standard_id}>
                      <td className="mono">{standard.standard_id}</td>
                      <td>{standard.title}</td>
                      <td>{STANDARD_ROLE_LABELS[standard.role]}</td>
                      <td>{STANDARD_STATUS_LABELS[standard.status]}</td>
                      <td>{standard.effective_at ?? '—'}</td>
                      <td>
                        <a href={standard.source_url} target="_blank" rel="noreferrer">
                          官方来源
                        </a>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="muted">{catalog.description}</p>
          </details>
        ) : null}

        <div className="filter-bar">
          <label>
            评估级别
            <select
              aria-label="国密证据评估级别"
              value={evidenceLevel}
              onChange={(event) => {
                setEvidenceLevel(Number(event.target.value) as 3 | 4);
                setEvidence(null);
                setEvidenceError('');
              }}
            >
              <option value={3}>第三级</option>
              <option value={4}>第四级</option>
            </select>
          </label>
          <button
            type="button"
            className="button button--primary"
            disabled={!effectiveProjectId || evidenceLoading}
            onClick={() => void runEvidence()}
          >
            {evidenceLoading ? '生成中…' : '生成控制项证据映射'}
          </button>
        </div>
        {evidenceError ? <ErrorBlock message={evidenceError} /> : null}
        {evidence && evidence.project_id === effectiveProjectId ? (
          <EvidenceReportView report={evidence} />
        ) : (
          <p className="muted">
            选择项目与级别后生成映射。报告只使用该项目当前资产，不接收证书/TLCP
            文件，也不会把缺少证据当成“未实施”。
          </p>
        )}
      </section>

      {loading && activeSubmission ? <LoadingBlock /> : null}
      {error ? <ErrorBlock message={error} onRetry={reload} /> : null}
      {snapshotStale && data ? (
        <p className="notice notice--warning">
          翻页期间资产快照发生变化（可能有新扫描完成），当前页与先前页来自不同快照。
          <button type="button" className="button button--small" onClick={reloadFirstPage}>
            重新加载第一页
          </button>
        </p>
      ) : null}

      {data ? (
        <>
          <section className="cards" aria-label="Guomi 评估摘要">
            <div className="metric">
              <span className="metric__label">评估资产</span>
              <span className="metric__value">{data.total}</span>
              <span className="metric__hint">当前资产快照</span>
            </div>
            <div className="metric">
              <span className="metric__label">规则包</span>
              <span className="metric__value metric__value--na">{data.rule_pack_version}</span>
              <span className="metric__hint">{data.rule_pack_id}</span>
            </div>
            <div className="metric">
              <span className="metric__label">上下文摘要</span>
              <span className="metric__value metric__value--na mono">
                {data.context_digest.slice(0, 19)}…
              </span>
              <span className="metric__hint">
                {data.context_scope === 'provided' ? '本次填写的上下文' : '默认空上下文'}
              </span>
            </div>
            <div className="metric">
              <span className="metric__label">合规声明</span>
              <span className="metric__value metric__value--na">否</span>
              <span className="metric__hint">静态工程证据，不是认证</span>
            </div>
          </section>

          <section className="panel">
            <h2 className="panel__title">结论分布</h2>
            <p>
              评估结论：
              {verdicts.map(([name, count]) => `${name} ${count}`).join('；') || '无资产'}
            </p>
            <p>
              国密暴露分类：
              {exposures.map(([name, count]) => `${name} ${count}`).join('；') || '无资产'}
            </p>
            <p className="muted">{data.limitation}</p>
          </section>

          {data.items.length === 0 ? (
            <EmptyBlock>该项目没有可评估的当前资产。空结果不等于不存在密码使用。</EmptyBlock>
          ) : (
            <>
              <div className="table-scroll panel">
                <table className="table">
                  <thead>
                    <tr>
                      <th scope="col">资产 / 用途</th>
                      <th scope="col">结论 / 暴露</th>
                      <th scope="col">SM2 用途</th>
                      <th scope="col">候选（人工决策）</th>
                      <th scope="col">五类影响</th>
                      <th scope="col">未知与人工复核</th>
                      <th scope="col">规则来源</th>
                      <th scope="col">操作</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.items.map((item) => (
                      <tr key={item.assessment_id}>
                        <td>
                          <strong>{item.asset_id}</strong>
                          <div className="muted">
                            {item.impacted_components.join(' / ') || '无组件范围'}
                          </div>
                        </td>
                        <td>
                          <span className="cell__strong">{item.verdict}</span>
                          <span className="muted">{item.exposure}</span>
                        </td>
                        <td>{item.sm2_role ?? '—'}</td>
                        <td>
                          {item.candidates.length
                            ? item.candidates.map((candidate) => (
                                <div key={`${candidate.algorithm_id}-${candidate.role}`}>
                                  <strong>{candidate.algorithm_id}</strong>
                                  <div className="muted">
                                    {candidate.role} · {candidate.parameter_sets.join(' / ')}
                                  </div>
                                </div>
                              ))
                            : '无国密替换候选'}
                        </td>
                        <td>
                          {item.candidates.length
                            ? item.candidates.flatMap((candidate) =>
                                candidate.impacts.map((impact) => (
                                  <div key={`${candidate.algorithm_id}-${impact.scope}`}>
                                    <span className="cell__strong">
                                      {IMPACT_LABELS[impact.scope]}
                                    </span>
                                    <span className="muted">{impact.description}</span>
                                  </div>
                                )),
                              )
                            : '无'}
                        </td>
                        <td>
                          {item.unknowns.length ? (
                            <p className="cell__warn">未知：{item.unknowns.join(', ')}</p>
                          ) : null}
                          <ul className="list">
                            {item.manual_review.map((message) => (
                              <li key={message}>{message}</li>
                            ))}
                          </ul>
                        </td>
                        <td>
                          <code>{item.rule.rule_id}</code> v{item.rule.rule_version}
                          <ul className="list">
                            {item.rule.references.map((reference) => (
                              <li key={reference.identifier}>
                                {reference.identifier} {reference.version ?? ''}
                              </li>
                            ))}
                          </ul>
                        </td>
                        <td>
                          <a
                            className="button button--small"
                            href={`#/assets?project=${effectiveProjectId}&asset=${item.asset_id}`}
                          >
                            查看资产
                          </a>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <nav className="pagination" aria-label="Guomi 评估分页">
                <button
                  type="button"
                  className="button button--small"
                  disabled={page === 0 || loading}
                  onClick={() => setPage((value) => Math.max(0, value - 1))}
                >
                  上一页
                </button>
                <span>
                  第 {page + 1} / {totalPages} 页（共 {data.total} 项）
                </span>
                <button
                  type="button"
                  className="button button--small"
                  disabled={page + 1 >= totalPages || loading}
                  onClick={() => setPage((value) => value + 1)}
                >
                  下一页
                </button>
              </nav>
            </>
          )}
        </>
      ) : null}
    </div>
  );
}
