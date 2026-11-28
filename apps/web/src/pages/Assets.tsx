import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { api } from '../api';
import { AssetDrawer } from '../components/AssetDrawer';
import { EmptyBlock, ErrorBlock, LoadingBlock } from '../components/StateBlock';
import { useAsync } from '../hooks/useAsync';
import { useOptionalProjectScope } from '../project-scope-context';
import type { AssetQuery, CryptoAsset } from '../types';

const DEFAULT_PAGE_SIZE = 10;
const PAGE_SIZES = [10, 25, 50, 100] as const;

function Options({ values }: { readonly values: Record<string, number> }) {
  return Object.keys(values)
    .sort()
    .map((value) => (
      <option value={value} key={value}>
        {value}（{values[value]}）
      </option>
    ));
}

function initialQueryValue(name: string): string {
  const query = window.location.hash.split('?')[1] ?? '';
  return new URLSearchParams(query).get(name) ?? '';
}

export function Assets() {
  const scope = useOptionalProjectScope();
  const scopedProjects = scope?.projects;
  const [projectId, setProjectId] = useState(() => initialQueryValue('project'));
  const [pageSize, setPageSize] = useState<number>(DEFAULT_PAGE_SIZE);
  const [searchInput, setSearchInput] = useState('');
  const [query, setQuery] = useState('');
  const [algorithm, setAlgorithm] = useState(() => initialQueryValue('algorithm'));
  const [usage, setUsage] = useState('');
  const [operation, setOperation] = useState('');
  const [library, setLibrary] = useState('');
  const [confidence, setConfidence] = useState('');
  const [findingStatus, setFindingStatus] = useState('');
  const [reviewStatus, setReviewStatus] = useState('');
  const [includeStale, setIncludeStale] = useState(() => initialQueryValue('stale') === 'true');
  const [sort, setSort] = useState('algorithm');
  const [order, setOrder] = useState<'asc' | 'desc'>('asc');
  const [page, setPage] = useState(0);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [detailId, setDetailId] = useState<string | null>(() => initialQueryValue('asset') || null);
  const [actionError, setActionError] = useState('');
  const effectiveProjectId = scope ? scope.selectedProjectId : projectId;

  // A deep link such as `#/assets?project=X&asset=Y` must land in project X's
  // list, not whatever the global selector happened to hold. Adopt the URL
  // parameter into the shared scope once on mount; later selections win.
  const adoptedDeepLink = useRef(false);
  useEffect(() => {
    if (adoptedDeepLink.current) return;
    adoptedDeepLink.current = true;
    if (scope && projectId && scope.selectedProjectId !== projectId) {
      scope.selectProject(projectId);
    }
  }, [scope, projectId]);

  const assetQuery = useMemo<AssetQuery>(
    () => ({
      project_id: effectiveProjectId || undefined,
      q: query || undefined,
      algorithm: algorithm || undefined,
      usage: usage || undefined,
      operation: operation || undefined,
      library: library || undefined,
      confidence: confidence || undefined,
      finding_status: findingStatus || undefined,
      review_status: reviewStatus || undefined,
      include_stale: includeStale,
      sort,
      order,
      limit: pageSize,
      offset: page * pageSize,
    }),
    [
      algorithm,
      confidence,
      findingStatus,
      includeStale,
      library,
      order,
      operation,
      page,
      pageSize,
      effectiveProjectId,
      query,
      reviewStatus,
      sort,
      usage,
    ],
  );
  const loader = useCallback(async () => {
    const [projects, assets] = await Promise.all([
      scopedProjects ? Promise.resolve(scopedProjects) : api.projects.list(),
      api.assets.list(assetQuery),
    ]);
    return { projects, assets };
  }, [assetQuery, scopedProjects]);
  const { data, error, loading, reload } = useAsync(loader);
  const scansLoader = useCallback(
    () => (effectiveProjectId ? api.scans.list(effectiveProjectId, 1) : Promise.resolve([])),
    [effectiveProjectId],
  );
  const { data: latestScans } = useAsync(scansLoader);
  const latestScan = latestScans?.[0] ?? null;

  const changePage = (next: number) => {
    setPage(Math.max(0, next));
    setSelected(new Set());
  };
  const resetPage = () => changePage(0);
  const toggle = (assetId: string) => {
    setSelected((current) => {
      const next = new Set(current);
      if (next.has(assetId)) next.delete(assetId);
      else next.add(assetId);
      return next;
    });
  };
  const review = async (assetIds: string[], status: string) => {
    setActionError('');
    try {
      await api.assets.review(assetIds, status);
      setSelected(new Set());
      reload();
    } catch (cause) {
      setActionError(cause instanceof Error ? cause.message : '复核操作失败');
      // The drawer is a fixed overlay over this page. Re-throw so its own
      // error block is shown instead of a message hidden underneath it.
      throw cause;
    }
  };
  const assets = data?.assets;
  const projects = scope?.projects ?? data?.projects ?? [];
  const fixtureProject = projects.find(
    (project) => project.project_id === effectiveProjectId && project.is_fixture,
  );
  const totalPages = Math.max(1, Math.ceil((assets?.matched ?? 0) / pageSize));
  const allOnPage = Boolean(
    assets?.items.length && assets.items.every((item) => selected.has(item.asset_id)),
  );
  const someOnPage = Boolean(assets?.items.some((item) => selected.has(item.asset_id)));

  return (
    <div className="page page--wide">
      <header className="page__header">
        <div className="page__heading">
          <span className="page__eyebrow">ASSET INVENTORY</span>
          <h1 className="page__title">密码资产</h1>
          <p className="page__subtitle">
            默认展示最新检测扫描中仍存在的资产；历史资产保留证据和复核决定，不混入当前统计。 PQC 与
            Guomi 使用独立规则包分别评估，候选不是自动替换指令。
          </p>
        </div>
        <div className="page__actions button-row">
          {latestScan ? (
            <>
              <a className="button" href={api.scans.scanReportUrl(latestScan.scan_id, 'json')}>
                导出 JSON
              </a>
              <a className="button" href={api.scans.scanReportUrl(latestScan.scan_id, 'html')}>
                导出 HTML
              </a>
            </>
          ) : (
            <span className="muted">选择有扫描记录的项目后可导出报告</span>
          )}
          <button type="button" className="button" onClick={reload} disabled={loading}>
            刷新
          </button>
        </div>
      </header>

      {fixtureProject ? (
        <p className="notice notice--warning">
          当前项目 <strong>{fixtureProject.name}</strong> 是测试 fixture：数据由可复现示例扫描生成，
          不是用户真实项目。
        </p>
      ) : null}

      <form
        className="filter-bar"
        onSubmit={(event) => {
          event.preventDefault();
          setQuery(searchInput.trim());
          resetPage();
        }}
      >
        <label>
          项目
          <select
            aria-label="资产项目"
            value={effectiveProjectId}
            onChange={(event) => {
              setProjectId(event.target.value);
              scope?.selectProject(event.target.value);
              setDetailId(null);
              resetPage();
            }}
          >
            <option value="">全部项目</option>
            {projects.map((project) => (
              <option value={project.project_id} key={project.project_id}>
                {project.name}
              </option>
            ))}
          </select>
        </label>
        <label className="filter-bar__search">
          搜索
          <input
            aria-label="搜索资产"
            value={searchInput}
            onChange={(event) => setSearchInput(event.target.value)}
            placeholder="算法、路径、库或资产 ID"
          />
        </label>
        <button type="submit" className="button button--primary">
          查询
        </button>
      </form>

      {assets ? (
        <div className="filter-bar filter-bar--secondary">
          <label>
            算法
            <select
              aria-label="按算法筛选"
              value={algorithm}
              onChange={(event) => {
                setAlgorithm(event.target.value);
                resetPage();
              }}
            >
              <option value="">全部</option>
              <Options values={assets.summary.by_algorithm} />
            </select>
          </label>
          <label>
            用途
            <select
              aria-label="按用途筛选"
              value={usage}
              onChange={(event) => {
                setUsage(event.target.value);
                resetPage();
              }}
            >
              <option value="">全部</option>
              <Options values={assets.summary.by_usage} />
            </select>
          </label>
          <label>
            操作
            <select
              aria-label="按操作筛选"
              value={operation}
              onChange={(event) => {
                setOperation(event.target.value);
                resetPage();
              }}
            >
              <option value="">全部</option>
              <Options values={assets.summary.by_operation} />
            </select>
          </label>
          <label>
            密码库
            <select
              aria-label="按密码库筛选"
              value={library}
              onChange={(event) => {
                setLibrary(event.target.value);
                resetPage();
              }}
            >
              <option value="">全部</option>
              <Options values={assets.summary.by_library} />
            </select>
          </label>
          <label>
            置信度
            <select
              aria-label="按置信度筛选"
              value={confidence}
              onChange={(event) => {
                setConfidence(event.target.value);
                resetPage();
              }}
            >
              <option value="">全部</option>
              <Options values={assets.summary.by_confidence} />
            </select>
          </label>
          <label>
            发现状态
            <select
              aria-label="按发现状态筛选"
              value={findingStatus}
              onChange={(event) => {
                setFindingStatus(event.target.value);
                resetPage();
              }}
            >
              <option value="">全部</option>
              <Options values={assets.summary.by_finding_status} />
            </select>
          </label>
          <label>
            复核状态
            <select
              aria-label="按复核状态筛选"
              value={reviewStatus}
              onChange={(event) => {
                setReviewStatus(event.target.value);
                resetPage();
              }}
            >
              <option value="">全部</option>
              <Options values={assets.summary.by_review_status} />
            </select>
          </label>
          <label>
            资产范围
            <select
              aria-label="资产范围"
              value={includeStale ? 'all' : 'current'}
              onChange={(event) => {
                setIncludeStale(event.target.value === 'all');
                resetPage();
              }}
            >
              <option value="current">当前资产（{assets.summary.current_total}）</option>
              <option value="all">当前 + 历史（{assets.summary.historical_total}）</option>
            </select>
          </label>
          <label>
            排序
            <select
              aria-label="资产排序"
              value={sort}
              onChange={(event) => {
                setSort(event.target.value);
                resetPage();
              }}
            >
              <option value="algorithm">算法</option>
              <option value="usage">用途</option>
              <option value="path">路径</option>
              <option value="library">密码库</option>
              <option value="confidence">置信度</option>
              <option value="review">复核状态</option>
              <option value="last_seen">最近扫描</option>
              <option value="findings">证据数</option>
            </select>
          </label>
          <button
            type="button"
            className="button button--small"
            onClick={() => {
              setOrder(order === 'asc' ? 'desc' : 'asc');
              resetPage();
            }}
          >
            {order === 'asc' ? '升序' : '降序'}
          </button>
        </div>
      ) : null}

      {selected.size ? (
        <div className="notice notice--info batch-bar">
          <span>已选择 {selected.size} 项</span>
          <button
            type="button"
            className="button button--small"
            onClick={() => void review([...selected], 'accepted').catch(() => undefined)}
          >
            批量接受
          </button>
          <button
            type="button"
            className="button button--small"
            onClick={() => {
              if (
                !window.confirm(
                  `将所选 ${selected.size} 项资产标记为 rejected？这会覆盖它们已有的人工复核结论。`,
                )
              ) {
                return;
              }
              void review([...selected], 'rejected').catch(() => undefined);
            }}
          >
            批量驳回
          </button>
          <button
            type="button"
            className="button button--small"
            onClick={() => {
              if (
                !window.confirm(
                  `将所选 ${selected.size} 项资产标记为待复核（needs_review）？这会覆盖它们已有的人工复核结论。`,
                )
              ) {
                return;
              }
              void review([...selected], 'needs_review').catch(() => undefined);
            }}
          >
            标记待复核
          </button>
        </div>
      ) : null}

      {loading && !data ? <LoadingBlock /> : null}
      {error ? <ErrorBlock message={error} onRetry={reload} /> : null}
      {actionError ? <ErrorBlock message={actionError} /> : null}
      {assets?.items.length === 0 ? (
        <EmptyBlock>
          没有匹配的资产。空结果不等于项目不存在密码使用，请检查扫描覆盖与筛选条件。
        </EmptyBlock>
      ) : null}

      {assets?.items.length ? (
        <>
          <p className="muted">
            显示 {assets.offset + 1}–{assets.offset + assets.items.length} / 匹配 {assets.matched}{' '}
            项；当前资产 {assets.summary.current_total}，历史资产 {assets.summary.stale_total}。
          </p>
          <div className="table-scroll">
            <table className="table asset-table">
              <thead>
                <tr>
                  <th scope="col">
                    <input
                      type="checkbox"
                      aria-label="选择本页全部资产"
                      checked={allOnPage}
                      ref={(element) => {
                        if (element) element.indeterminate = someOnPage && !allOnPage;
                      }}
                      onChange={() => {
                        setSelected((current) => {
                          const next = new Set(current);
                          for (const item of assets.items) {
                            if (allOnPage) next.delete(item.asset_id);
                            else next.add(item.asset_id);
                          }
                          return next;
                        });
                      }}
                    />
                  </th>
                  <th scope="col">算法 / 用途</th>
                  <th scope="col">文件 / 模块</th>
                  <th scope="col">密码库</th>
                  <th scope="col">PQC</th>
                  <th scope="col">Guomi</th>
                  <th scope="col">发现 / 复核</th>
                  <th scope="col">操作</th>
                </tr>
              </thead>
              <tbody>
                {assets.items.map((asset) => (
                  <AssetRow
                    key={asset.asset_id}
                    asset={asset}
                    checked={selected.has(asset.asset_id)}
                    onToggle={() => toggle(asset.asset_id)}
                    onDetail={() => setDetailId(asset.asset_id)}
                  />
                ))}
              </tbody>
            </table>
          </div>
          <nav className="pagination" aria-label="资产分页">
            <label className="pagination__size">
              每页
              <select
                aria-label="每页资产数量"
                value={pageSize}
                onChange={(event) => {
                  setPageSize(Number(event.target.value));
                  resetPage();
                }}
              >
                {PAGE_SIZES.map((size) => (
                  <option value={size} key={size}>
                    {size}
                  </option>
                ))}
              </select>
            </label>
            <button
              type="button"
              className="button button--small"
              disabled={page === 0}
              onClick={() => changePage(page - 1)}
            >
              上一页
            </button>
            <span>
              第 {page + 1} / {totalPages} 页
            </span>
            <button
              type="button"
              className="button button--small"
              disabled={page + 1 >= totalPages}
              onClick={() => changePage(page + 1)}
            >
              下一页
            </button>
          </nav>
          <p className="notice notice--info">{assets.limitation}</p>
        </>
      ) : null}

      {detailId ? (
        <AssetDrawer assetId={detailId} onClose={() => setDetailId(null)} onReview={review} />
      ) : null}
    </div>
  );
}

function AssetRow({
  asset,
  checked,
  onToggle,
  onDetail,
}: {
  readonly asset: CryptoAsset;
  readonly checked: boolean;
  readonly onToggle: () => void;
  readonly onDetail: () => void;
}) {
  const first = asset.source_locations[0];
  const pqc = asset.pqc_assessment;
  const pqcCandidates = pqc?.candidates.map((item) => item.algorithm_id).join(', ') ?? '';
  const guomi = asset.guomi_assessment;
  const guomiCandidates =
    guomi?.candidates.map((item) => `${item.algorithm_id}/${item.role}`).join(', ') ?? '';
  return (
    <tr>
      <td>
        <input
          type="checkbox"
          aria-label={`选择资产 ${asset.algorithm_id}`}
          checked={checked}
          onChange={onToggle}
        />
      </td>
      <td>
        <strong>{asset.algorithm_id}</strong>
        <div className="muted">
          {asset.usage_type} / {asset.operation}
        </div>
      </td>
      <td className="mono cell__path">
        {first ? `${first.path}:${first.line_start}` : '—'}
        {asset.source_locations.length > 1 ? `（另 ${asset.source_locations.length - 1} 处）` : ''}
      </td>
      <td>{asset.library_id ?? '未解析'}</td>
      <td>
        {pqc ? (
          <>
            <span className="cell__strong">{pqc.verdict}</span>
            <div className="muted">{pqc.exposure}</div>
            {pqcCandidates ? <div className="muted">候选：{pqcCandidates}</div> : null}
          </>
        ) : (
          '未评估'
        )}
      </td>
      <td>
        {guomi ? (
          <>
            <span className="cell__strong">{guomi.verdict}</span>
            <div className="muted">{guomi.exposure}</div>
            {guomi.sm2_role ? <div className="muted">SM2：{guomi.sm2_role}</div> : null}
            {guomiCandidates ? <div className="muted">候选：{guomiCandidates}</div> : null}
          </>
        ) : (
          '未评估'
        )}
      </td>
      <td>
        <span className="cell__strong">{asset.finding_status}</span>
        <div className="muted">
          {asset.review_status} · {asset.confidence_level} · {asset.finding_count} 条证据
        </div>
        {!asset.is_current ? <div className="cell__warn">历史资产</div> : null}
      </td>
      <td>
        <button type="button" className="button button--small" onClick={onDetail}>
          详情
        </button>
      </td>
    </tr>
  );
}
