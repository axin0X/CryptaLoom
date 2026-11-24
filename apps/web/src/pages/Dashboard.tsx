import { api } from '../api';
import { ErrorBlock, LoadingBlock } from '../components/StateBlock';
import { StatusBadge } from '../components/StatusBadge';
import { useAsync } from '../hooks/useAsync';
import type { AssetSummary } from '../types';

const EMPTY_INVENTORY: AssetSummary = {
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
};

function Distribution({
  title,
  values,
}: {
  readonly title: string;
  readonly values: Record<string, number>;
}) {
  const entries = Object.entries(values).sort(([, a], [, b]) => b - a);
  const max = Math.max(1, ...entries.map(([, count]) => count));
  return (
    <section className="panel">
      <h2 className="panel__title">{title}</h2>
      {entries.length === 0 ? (
        <p className="muted">暂无资产统计；先完成一次启用检测的扫描。</p>
      ) : (
        <div className="distribution">
          {entries.map(([name, count]) => (
            <div className="distribution__row" key={name}>
              <span className="distribution__label" title={name}>
                {name}
              </span>
              <span className="distribution__track">
                <span className="distribution__fill" style={{ width: `${(count / max) * 100}%` }} />
              </span>
              <strong>{count}</strong>
            </div>
          ))}
        </div>
      )}
    </section>
  );
}

export function Dashboard({
  onNavigate,
}: {
  readonly onNavigate?: (page: 'projects' | 'scans' | 'assets') => void;
}) {
  const { data, error, loading, reload } = useAsync(api.summary);
  const inventory = data?.asset_inventory ?? EMPTY_INVENTORY;
  const latest = data?.scans.recent?.[0];
  const detection = data && data.assets.available ? data.assets : null;
  const detectionMessage = data
    ? data.assets.available
      ? data.assets.limitation
      : data.assets.reason
    : '';

  return (
    <div className="page">
      <header className="page__header">
        <div className="page__heading">
          <span className="page__eyebrow">WORKSPACE OVERVIEW</span>
          <h1 className="page__title">总览</h1>
          <p className="page__subtitle">
            指标为全部项目汇总；资产统计来自 SQLite，而不是命中条数或示例数据。
          </p>
        </div>
        <div className="page__actions">
          <button type="button" className="button" onClick={() => onNavigate?.('scans')}>
            查看扫描
          </button>
          <button
            type="button"
            className="button button--primary"
            onClick={() => onNavigate?.('projects')}
          >
            添加项目
          </button>
          <button
            type="button"
            className="button button--ghost"
            onClick={reload}
            disabled={loading}
          >
            刷新
          </button>
        </div>
      </header>

      {loading && !data ? <LoadingBlock /> : null}
      {error ? <ErrorBlock message={error} onRetry={reload} /> : null}
      {data ? (
        <>
          {data.projects.total === 0 ? (
            <section className="onboarding">
              <div className="onboarding__text">
                <span className="page__eyebrow">开始使用</span>
                <h2>把第一个代码库交给 CryptaLoom</h2>
                <p>
                  登记本机项目目录后即可运行只读扫描，得到密码资产、证据与迁移候选。
                  扫描不会执行源码，也不会把文件上传到外部服务。
                </p>
              </div>
              <button
                type="button"
                className="button button--primary"
                onClick={() => onNavigate?.('projects')}
              >
                添加第一个项目
              </button>
            </section>
          ) : null}

          <div className="stats-row">
            <div className="stat stat--accent">
              <span className="stat__label">扫描项目</span>
              <strong>{data.projects.total}</strong>
              <span className="stat__note">已登记的本机代码目录</span>
            </div>
            <div className="stat stat--primary">
              <span className="stat__label">当前资产（最新检测扫描）</span>
              <strong>{inventory.current_total}</strong>
              <span className="stat__note">
                历史资产 {inventory.stale_total}；全部记录 {inventory.historical_total}
              </span>
            </div>
            <div className={inventory.needs_review > 0 ? 'stat stat--attention' : 'stat'}>
              <span className="stat__label">待复核（needs_review）</span>
              <strong>{inventory.needs_review}</strong>
              <span className="stat__note">
                {inventory.needs_review > 0
                  ? '建议先处理复核，再生成迁移计划'
                  : '当前没有待复核资产'}
              </span>
            </div>
            <div className="stat stat--compact">
              <span className="stat__label">最近扫描</span>
              <strong>{latest ? <StatusBadge status={latest.status} /> : '无'}</strong>
              {latest ? (
                <>
                  <span className="stat__note">
                    {latest.started_at.slice(0, 16).replace('T', ' ')} UTC
                  </span>
                  <span className="stat__note mono">{latest.scan_id.slice(0, 18)}</span>
                </>
              ) : (
                <span className="stat__note">尚未运行扫描</span>
              )}
            </div>
          </div>

          <section className="notice notice--info">
            <div className="notice__heading">
              <h2 className="notice__title">统计范围与边界</h2>
              <span className="notice__tag">只读工程摘要</span>
            </div>
            <p>
              覆盖 {data.projects.total} 个项目，累计 {data.coverage.files_scanned} 个文件、{' '}
              {data.coverage.bytes_scanned} 字节；这些是累计扫描工作量，不是去重项目文件数。 当前有{' '}
              {inventory.unreviewed} 个未复核资产；PQC 迁移评估可在“PQC 评估”页运行，国密评估可在
              “国密评估”页运行；迁移计划与验证已可用。
            </p>
            <p>{detectionMessage}</p>
          </section>

          <div className="panels-grid">
            <Distribution title="按算法统计" values={inventory.by_algorithm} />
            <Distribution title="按用途统计" values={inventory.by_usage} />
          </div>
          <div className="panels-grid">
            <Distribution title="按操作统计" values={inventory.by_operation} />
            <Distribution title="按密码库统计" values={inventory.by_library} />
          </div>

          <section className="panel">
            <div className="panel__heading">
              <div>
                <h2 className="panel__title">检测与扫描记录</h2>
                <p className="panel__subtitle">检测命中与去重资产分开展示。</p>
              </div>
              <button type="button" className="text-button" onClick={() => onNavigate?.('scans')}>
                查看扫描记录 →
              </button>
            </div>
            {detection ? (
              <p>
                原始命中 {detection.measured.total} 条，其中 confirmed{' '}
                {detection.measured.confirmed}、candidate {detection.measured.candidate}、degraded{' '}
                {detection.measured.degraded}。命中数与上方去重资产数不混用。
              </p>
            ) : (
              <p>本服务未启用规则检测；去重资产只来自已有扫描记录。</p>
            )}
            <p className="muted">{data.coverage.note}</p>
          </section>
        </>
      ) : null}
    </div>
  );
}
