import { useCallback, useMemo, useRef, useState } from 'react';
import { api } from '../api';
import { EmptyBlock, ErrorBlock, LoadingBlock } from '../components/StateBlock';
import { useAsync } from '../hooks/useAsync';
import { useOptionalProjectScope } from '../project-scope-context';
import type { PQCAssessment, PQCContextInput } from '../types';

const PAGE_SIZE = 50;

interface Submission {
  readonly projectId: string;
  readonly context: PQCContextInput;
}

function initialProject(): string {
  const query = window.location.hash.split('?')[1] ?? '';
  return new URLSearchParams(query).get('project') ?? '';
}

function optionalNumber(value: string, label: string): number | null {
  if (!value.trim()) return null;
  const parsed = Number(value);
  if (!Number.isInteger(parsed) || parsed < 0) {
    throw new Error(`${label}必须是非负整数`);
  }
  return parsed;
}

function optionalPositive(value: string, label: string): number | null {
  if (!value.trim()) return null;
  const parsed = Number(value);
  if (!Number.isInteger(parsed) || parsed < 1) {
    throw new Error(`${label}必须是正整数`);
  }
  return parsed;
}

function countBy(items: PQCAssessment[], key: 'verdict' | 'exposure'): Array<[string, number]> {
  const counts = new Map<string, number>();
  for (const item of items) counts.set(item[key], (counts.get(item[key]) ?? 0) + 1);
  return [...counts.entries()].sort(([left], [right]) => left.localeCompare(right));
}

export function Pqc() {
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
  const [dataYears, setDataYears] = useState('');
  const [migrationYears, setMigrationYears] = useState('');
  const [protocol, setProtocol] = useState('');
  const [performance, setPerformance] = useState('');
  const [maxSignature, setMaxSignature] = useState('');
  const [maxPublicKey, setMaxPublicKey] = useState('');
  const [maxCiphertext, setMaxCiphertext] = useState('');
  const [formError, setFormError] = useState('');
  const snapshotBaseline = useRef<string | null>(null);
  const [snapshotStale, setSnapshotStale] = useState(false);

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
    const result = await api.projects.assessPqc(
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
    try {
      const context: PQCContextInput = {
        data_confidentiality_years: optionalNumber(dataYears, '数据保密年限'),
        migration_duration_years: optionalNumber(migrationYears, '迁移周期'),
        deployment_protocol: protocol.trim() || null,
        performance_constraints: performance
          .split(',')
          .map((item) => item.trim())
          .filter(Boolean),
        max_signature_bytes: optionalPositive(maxSignature, '签名尺寸上限'),
        max_public_key_bytes: optionalPositive(maxPublicKey, '公钥尺寸上限'),
        max_ciphertext_bytes: optionalPositive(maxCiphertext, '密文尺寸上限'),
      };
      setSubmitted({ projectId: effectiveProjectId, context });
      setPage(0);
      snapshotBaseline.current = null;
      setSnapshotStale(false);
    } catch (cause) {
      setFormError(cause instanceof Error ? cause.message : '上下文输入无效');
    }
  };

  const totalPages = Math.max(1, Math.ceil((data?.total ?? 0) / PAGE_SIZE));

  return (
    <div className="page page--wide">
      <header className="page__header">
        <div className="page__heading">
          <span className="page__eyebrow">POST-QUANTUM ASSESSMENT</span>
          <h1 className="page__title">PQC 迁移评估</h1>
          <p className="page__subtitle">
            按资产用途和可选部署上下文评估后量子迁移。候选算法不是替换指令，评估也不代表迁移已开始或完成。
          </p>
        </div>
        <span className="badge badge--queued">Guomi 独立评估</span>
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
          留空的事实不会被猜成默认值，而会进入未知项和人工复核。所有字段只用于本次只读评估。
        </p>
        <div className="filter-bar">
          <label>
            项目
            <select
              aria-label="PQC 评估项目"
              value={effectiveProjectId}
              onChange={(event) => {
                setProjectId(event.target.value);
                scope?.selectProject(event.target.value);
                setSubmitted(null);
                setPage(0);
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
            数据保密年限
            <input
              aria-label="数据保密年限"
              inputMode="numeric"
              value={dataYears}
              onChange={(event) => setDataYears(event.target.value)}
              placeholder="例如 10"
            />
          </label>
          <label>
            迁移周期（年）
            <input
              aria-label="迁移周期"
              inputMode="numeric"
              value={migrationYears}
              onChange={(event) => setMigrationYears(event.target.value)}
              placeholder="例如 3"
            />
          </label>
          <label>
            部署协议
            <input
              aria-label="部署协议"
              value={protocol}
              onChange={(event) => setProtocol(event.target.value)}
              placeholder="例如 TLS 1.3"
            />
          </label>
          <label>
            性能约束
            <input
              aria-label="性能约束"
              value={performance}
              onChange={(event) => setPerformance(event.target.value)}
              placeholder="逗号分隔，例如 handshake-latency"
            />
          </label>
          <label>
            签名尺寸上限（字节）
            <input
              aria-label="签名尺寸上限"
              inputMode="numeric"
              value={maxSignature}
              onChange={(event) => setMaxSignature(event.target.value)}
            />
          </label>
          <label>
            公钥尺寸上限（字节）
            <input
              aria-label="公钥尺寸上限"
              inputMode="numeric"
              value={maxPublicKey}
              onChange={(event) => setMaxPublicKey(event.target.value)}
            />
          </label>
          <label>
            密文尺寸上限（字节）
            <input
              aria-label="密文尺寸上限"
              inputMode="numeric"
              value={maxCiphertext}
              onChange={(event) => setMaxCiphertext(event.target.value)}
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
          选择项目并运行评估；结果将来自后端规则包和当前资产快照。
        </p>
      ) : null}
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
          <section className="cards" aria-label="PQC 评估摘要">
            <div className="metric">
              <span className="metric__label">评估资产</span>
              <span className="metric__value">{data.total}</span>
              <span className="metric__hint">当前资产快照</span>
            </div>
            <div className="metric">
              <span className="metric__label">迁移状态</span>
              <span className="metric__value metric__value--na">尚未开始</span>
              <span className="metric__hint">评估不会修改源码</span>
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
          </section>

          <section className="panel">
            <h2 className="panel__title">结论分布</h2>
            <p>
              评估结论：
              {verdicts.map(([name, count]) => `${name} ${count}`).join('；') || '无资产'}
            </p>
            <p>
              量子暴露分类：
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
                      <th scope="col">候选（人工决策）</th>
                      <th scope="col">风险与未知</th>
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
                          <div className="cell__warn">迁移状态：{item.migration_status}</div>
                        </td>
                        <td>
                          {item.candidates.length
                            ? item.candidates.map((candidate) => (
                                <div key={candidate.algorithm_id}>
                                  <strong>{candidate.algorithm_id}</strong>
                                  <div className="muted">
                                    {candidate.parameter_sets.join(' / ')}
                                  </div>
                                  {candidate.constraint_checks.length ? (
                                    <div className="cell__warn">
                                      {candidate.constraint_checks.length} 项尺寸/性能待验证
                                    </div>
                                  ) : null}
                                </div>
                              ))
                            : '无 PQC 替换候选'}
                        </td>
                        <td>
                          <ul className="list">
                            {item.risk_factors.map((factor) => (
                              <li key={factor.factor_id}>{factor.description}</li>
                            ))}
                          </ul>
                          {item.unknowns.length ? (
                            <p className="cell__warn">未知：{item.unknowns.join(', ')}</p>
                          ) : null}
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
              <nav className="pagination" aria-label="PQC 评估分页">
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
