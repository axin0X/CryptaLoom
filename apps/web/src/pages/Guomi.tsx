import { useCallback, useMemo, useState } from 'react';
import { api } from '../api';
import { EmptyBlock, ErrorBlock, LoadingBlock } from '../components/StateBlock';
import { useAsync } from '../hooks/useAsync';
import { useOptionalProjectScope } from '../project-scope-context';
import type { GuomiAssessment, GuomiContextInput, GuomiImpactScope } from '../types';

const PAGE_SIZE = 50;

const IMPACT_LABELS: Record<GuomiImpactScope, string> = {
  interface: '接口',
  certificate: '证书',
  protocol: '协议',
  key_management: '密钥管理',
  data_format: '数据格式',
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

  const effectiveProjectId =
    scope?.selectedProjectId || '' || projectId || projects?.[0]?.project_id || '';
  const activeSubmission =
    submitted && submitted.projectId === effectiveProjectId ? submitted : null;

  const assessmentLoader = useCallback(
    () =>
      activeSubmission
        ? api.projects.assessGuomi(
            activeSubmission.projectId,
            activeSubmission.context,
            PAGE_SIZE,
            page * PAGE_SIZE,
          )
        : Promise.resolve(null),
    [activeSubmission, page],
  );
  const { data, error, loading, reload } = useAsync(assessmentLoader);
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
      {loading && activeSubmission ? <LoadingBlock /> : null}
      {error ? <ErrorBlock message={error} onRetry={reload} /> : null}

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
