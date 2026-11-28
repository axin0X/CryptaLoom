import { useCallback, useEffect, useMemo, useState } from 'react';
import { api } from '../api';
import { Pagination } from '../components/Pagination';
import { EmptyBlock, ErrorBlock, LoadingBlock } from '../components/StateBlock';
import { StatusBadge } from '../components/StatusBadge';
import { useAsync } from '../hooks/useAsync';
import type { Finding, ScanEntries, ScanFindings, ScanPageItem, ScanRun } from '../types';

const ACTIVE: ReadonlySet<string> = new Set(['queued', 'running']);
const POLL_MS = 1500;
const PAGE_SIZE = 50;
const DETAIL_PAGE_SIZE = 50;

function formatTime(value: string | null): string {
  if (!value) return '—';
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString();
}

function duration(scan: ScanRun): string {
  if (!scan.finished_at) return '—';
  const start = new Date(scan.started_at).getTime();
  const end = new Date(scan.finished_at).getTime();
  if (Number.isNaN(start) || Number.isNaN(end)) return '—';
  const ms = Math.max(0, end - start);
  return ms < 1000 ? `${ms} ms` : `${(ms / 1000).toFixed(2)} s`;
}

export function ScanHistory() {
  const [offset, setOffset] = useState(0);
  const [message, setMessage] = useState<{ kind: 'ok' | 'error'; text: string } | null>(null);
  const loader = useCallback(() => api.scans.page(undefined, PAGE_SIZE, offset), [offset]);
  const { data: page, error, loading, reload } = useAsync(loader);
  const [selected, setSelected] = useState<string | null>(null);

  const scans = page?.items;
  const total = page?.matched ?? 0;
  const hasActive = useMemo(() => (scans ?? []).some((scan) => ACTIVE.has(scan.status)), [scans]);

  useEffect(() => {
    if (!hasActive) return undefined;
    const timer = window.setInterval(reload, POLL_MS);
    return () => window.clearInterval(timer);
  }, [hasActive, reload]);

  const cancel = async (scan: ScanRun) => {
    try {
      await api.scans.cancel(scan.scan_id);
      reload();
    } catch {
      reload();
    }
  };

  const remove = async (scan: ScanPageItem) => {
    if (!scan.deletable) return;
    if (
      !window.confirm(
        `删除扫描记录 ${scan.scan_id.slice(0, 14)}？该扫描的条目、命中和图构建会一起删除；` +
          '项目资产与其他扫描保留，但资产/图节点里指向这次扫描的来源将不再可解析。此操作不可撤销。',
      )
    ) {
      return;
    }
    setMessage(null);
    try {
      await api.scans.remove(scan.scan_id);
      setMessage({ kind: 'ok', text: '扫描记录已删除。' });
      if (scans && scans.length === 1 && offset > 0) setOffset(offset - PAGE_SIZE);
      else reload();
    } catch (error_) {
      setMessage({
        kind: 'error',
        text: error_ instanceof Error ? error_.message : '删除扫描记录失败',
      });
      reload();
    }
  };

  return (
    <div className="page">
      <header className="page__header">
        <div className="page__heading">
          <span className="page__eyebrow">SCAN HISTORY</span>
          <h1 className="page__title">扫描记录</h1>
          <p className="page__subtitle">
            每次扫描的实际覆盖范围、跳过原因与错误都会记录在这里。进行中的任务每 {POLL_MS / 1000}{' '}
            秒自动刷新；列表按 50 条分页，更早记录仍可访问。
          </p>
        </div>
        <div className="page__actions">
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

      {message ? (
        <p
          className={message.kind === 'ok' ? 'flash flash--ok' : 'flash flash--error'}
          role={message.kind === 'error' ? 'alert' : 'status'}
        >
          {message.text}
        </p>
      ) : null}

      {loading && !page ? <LoadingBlock /> : null}
      {error ? <ErrorBlock message={error} onRetry={reload} /> : null}

      {page && total === 0 ? (
        <EmptyBlock>
          还没有扫描记录。到「项目」页面对某个项目点击「扫描」，这里会显示真实的任务状态。
        </EmptyBlock>
      ) : null}

      {page && total > 0 ? (
        <>
          <div className="table-toolbar">
            <p className="panel__subtitle">扫描历史共 {total} 条</p>
            <Pagination
              offset={offset}
              limit={PAGE_SIZE}
              total={total}
              onChange={setOffset}
              label="扫描记录分页"
            />
          </div>
          <table className="table">
            <thead>
              <tr>
                <th scope="col">扫描</th>
                <th scope="col">项目</th>
                <th scope="col">状态</th>
                <th scope="col">文件</th>
                <th scope="col">处理字节</th>
                <th scope="col">耗时</th>
                <th scope="col">开始</th>
                <th scope="col">操作</th>
              </tr>
            </thead>
            <tbody>
              {(scans ?? []).map((scan) => (
                <tr key={scan.scan_id}>
                  <td className="mono">{scan.scan_id.slice(0, 14)}</td>
                  <td className="mono">{scan.project_id.slice(0, 12)}</td>
                  <td>
                    <StatusBadge status={scan.status} />
                    {scan.warnings.length > 0 ? (
                      <span className="cell__warn" title={scan.warnings.join('\n')}>
                        {scan.warnings.length} 条提示
                      </span>
                    ) : null}
                  </td>
                  <td>{scan.summary.files_scanned ?? 0}</td>
                  <td>{scan.summary.bytes_scanned ?? 0}</td>
                  <td>{duration(scan)}</td>
                  <td>{formatTime(scan.started_at)}</td>
                  <td className="cell__actions cell__actions--stack">
                    <button
                      type="button"
                      className="button button--small"
                      onClick={() => setSelected(scan.scan_id)}
                    >
                      详情
                    </button>
                    {ACTIVE.has(scan.status) ? (
                      <button
                        type="button"
                        className="button button--small button--danger"
                        onClick={() => void cancel(scan)}
                      >
                        取消
                      </button>
                    ) : (
                      <button
                        type="button"
                        className="button button--small button--danger-ghost"
                        onClick={() => void remove(scan)}
                        disabled={!scan.deletable}
                        title={scan.delete_block_reason ?? '删除这条扫描记录'}
                      >
                        删除
                      </button>
                    )}
                    {!ACTIVE.has(scan.status) && !scan.deletable && scan.delete_block_reason ? (
                      <span className="cell__action-note">{scan.delete_block_reason}</span>
                    ) : null}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      ) : null}

      {selected ? <ScanDetail scanId={selected} onClose={() => setSelected(null)} /> : null}
    </div>
  );
}

function ScanDetail({
  scanId,
  onClose,
}: {
  readonly scanId: string;
  readonly onClose: () => void;
}) {
  const [entryOffset, setEntryOffset] = useState(0);
  const [findingOffset, setFindingOffset] = useState(0);
  const loader = useCallback(
    async () => ({
      scan: await api.scans.get(scanId),
      entries: await api.scans.entries(scanId, undefined, DETAIL_PAGE_SIZE, entryOffset),
      findings: await api.scans.findings(scanId, DETAIL_PAGE_SIZE, findingOffset),
    }),
    [scanId, entryOffset, findingOffset],
  );
  const { data, error, loading, reload } = useAsync(loader);
  const [showCbom, setShowCbom] = useState(false);

  return (
    <section className="panel panel--detail" aria-labelledby="detail-heading">
      <div className="panel__header">
        <h2 id="detail-heading" className="panel__title">
          扫描详情 <span className="mono">{scanId}</span>
        </h2>
        <div className="button-row">
          <a className="button button--small" href={api.scans.scanReportUrl(scanId, 'json')}>
            JSON 报告
          </a>
          <a className="button button--small" href={api.scans.scanReportUrl(scanId, 'html')}>
            HTML 报告
          </a>
          <a className="button button--small" href={api.scans.sarifReportUrl(scanId)}>
            SARIF 报告
          </a>
          <button
            type="button"
            className="button button--small"
            aria-expanded={showCbom}
            onClick={() => setShowCbom((value) => !value)}
          >
            CBOM 导出
          </button>
          <button type="button" className="button button--small" onClick={reload}>
            刷新
          </button>
          <button type="button" className="button button--small" onClick={onClose}>
            关闭
          </button>
        </div>
      </div>

      {loading && !data ? <LoadingBlock /> : null}
      {error ? <ErrorBlock message={error} onRetry={reload} /> : null}

      {data ? (
        <>
          <dl className="facts">
            <dt>状态</dt>
            <dd>
              <StatusBadge status={data.scan.status} />
            </dd>
            <dt>覆盖文件</dt>
            <dd>
              {data.scan.scope?.file_count ?? 0} 个 · {data.scan.summary.files_skipped ?? 0} 跳过 ·{' '}
              {data.scan.summary.dirs_excluded ?? 0} 目录被排除
            </dd>
            <dt>语言</dt>
            <dd>{data.scan.scope?.languages.join(', ') || '（无源文件）'}</dd>
            <dt>截断</dt>
            <dd>{data.scan.scope?.truncated ? '是（达到深度或条目上限）' : '否'}</dd>
          </dl>

          <CoverageStats summary={data.scan.summary} scopeTruncated={data.scan.scope?.truncated} />

          {showCbom ? <CbomPanel scanId={scanId} /> : null}

          <div className="table-toolbar">
            <h3 className="entries__title">扫描条目</h3>
            <Pagination
              offset={entryOffset}
              limit={DETAIL_PAGE_SIZE}
              total={data.entries.matched}
              onChange={setEntryOffset}
              label="扫描条目分页"
            />
          </div>
          <EntryTable entries={data.entries} />

          <div className="table-toolbar">
            <h3 className="entries__title">密码语义命中</h3>
            <Pagination
              offset={findingOffset}
              limit={DETAIL_PAGE_SIZE}
              total={data.findings.matched}
              onChange={setFindingOffset}
              label="扫描命中分页"
            />
          </div>
          <FindingTable findings={data.findings} />

          {data.scan.errors.length > 0 ? (
            <div className="notice notice--warning" role="alert">
              <h3 className="notice__title">错误</h3>
              <ul className="list">
                {data.scan.errors.map((message) => (
                  <li key={message}>{message}</li>
                ))}
              </ul>
            </div>
          ) : null}

          {data.scan.warnings.length > 0 ? (
            <div className="notice notice--info">
              <h3 className="notice__title">提示</h3>
              <ul className="list">
                {data.scan.warnings.map((message) => (
                  <li key={message}>{message}</li>
                ))}
              </ul>
            </div>
          ) : null}
        </>
      ) : null}
    </section>
  );
}

const COMPLETENESS_LABEL: Record<string, string> = {
  complete: '完整（completed 且未截断）',
  incomplete: '不完整（partial 或存在截断）',
  unknown: '未知（扫描失败/取消/非终态）',
};

/** CBOM export entry + summary. All numbers come from the API envelope
 * (same read-only adapter as the CLI); the UI never hardcodes statistics. */
function CbomPanel({ scanId }: { readonly scanId: string }) {
  const loader = useCallback(() => api.scans.cbom(scanId), [scanId]);
  const { data, error, loading, reload } = useAsync(loader);

  return (
    <div className="notice notice--info" aria-labelledby="cbom-heading">
      <h3 id="cbom-heading" className="notice__title">
        CBOM 导出（CycloneDX 1.7）
      </h3>
      {loading && !data ? <LoadingBlock /> : null}
      {error ? <ErrorBlock message={error} onRetry={reload} /> : null}
      {data ? (
        <>
          <div className="button-row">
            <a className="button button--small" href={api.scans.cbomReportUrl(scanId)}>
              下载 CBOM 文件
            </a>
          </div>
          <dl className="facts">
            <dt>规范 / Schema</dt>
            <dd>
              CycloneDX {data.summary.spec_version} · 官方 Schema tag {data.schema.schema_tag}
              （已本地校验）
            </dd>
            <dt>导出器版本</dt>
            <dd>{data.summary.exporter_version}</dd>
            <dt>密码资产 / 库组件</dt>
            <dd>
              {data.summary.cryptographic_assets} 个资产 · {data.summary.library_components}{' '}
              个库组件 · {data.summary.dependencies} 条依赖
            </dd>
            <dt>完整性</dt>
            <dd>{COMPLETENESS_LABEL[data.summary.completeness] ?? data.summary.completeness}</dd>
            <dt>未映射提示</dt>
            <dd>{data.summary.warnings_total} 条 warning</dd>
          </dl>
          {data.warnings.length > 0 ? (
            <ul className="list">
              {data.warnings.map((warning) => (
                <li key={warning.code}>
                  <span className="mono">{warning.code}</span> ×{warning.count}：{warning.message}
                </li>
              ))}
            </ul>
          ) : null}
          <p>
            证据强度、事实状态、复核状态与限制保留在 <span className="mono">cryptaloom:</span>{' '}
            命名空间 properties；不读该命名空间的工具会忽略这些维度。
            {data.summary.reserved_asset_types_not_emitted.length > 0
              ? ` 证书/协议/密钥材料（${data.summary.reserved_asset_types_not_emitted.join('、')}）映射规则已定义，本版本不产出。`
              : null}
          </p>
        </>
      ) : null}
    </div>
  );
}

function CoverageStats({
  summary,
  scopeTruncated,
}: {
  readonly summary: Record<string, number>;
  readonly scopeTruncated: boolean | undefined;
}) {
  const get = (key: string): number => summary[key] ?? 0;
  // Older scans do not carry the newer counters: show "—" (not recorded),
  // never a fabricated 0.
  const optional = (key: string): number | string => (key in summary ? get(key) : '—');
  const excluded =
    get('dirs_excluded') + get('files_ignored') + get('files_gitignored') + get('dirs_gitignored');
  const rows: ReadonlyArray<readonly [string, number | string]> = [
    ['eligible（发现源文件，含依赖清单）', get('files_scanned')],
    ['manifests（依赖清单，未解析）', optional('files_manifest')],
    ['scanned（已分析）', get('files_analyzed')],
    ['parsed（解析成功）', get('files_parsed')],
    ['parse failed（解析失败）', get('files_parse_failed')],
    ['unsupported（不支持语言）', get('files_unsupported')],
    ['skipped（跳过）', get('files_skipped')],
    ['excluded（排除/忽略，目录+文件）', excluded],
    ['excluded dirs（排除目录）', get('dirs_excluded') + get('dirs_gitignored')],
    ['excluded files（忽略文件）', get('files_ignored') + get('files_gitignored')],
    ['errors（错误）', get('errors')],
    ['truncated（截断）', scopeTruncated === undefined ? '—' : scopeTruncated ? '是' : '否'],
    ['条目上限丢弃源文件数', optional('source_files_dropped')],
    ['max_depth 剪枝目录数', optional('depth_limited_dirs')],
  ];
  const breakdown: ReadonlyArray<readonly [string, number]> = [
    ['confirmed（确认）', get('findings_confirmed')],
    ['candidate（候选）', get('findings_candidate')],
    ['unknown（用途未知）', get('findings_unknown')],
    ['degraded（降级）', get('findings_degraded')],
  ];
  return (
    <section className="entries" aria-labelledby="coverage-heading">
      <h3 id="coverage-heading" className="entries__title">
        统一覆盖统计 <span className="muted">（与 JSON/HTML/SARIF 报告同源）</span>
      </h3>
      <table className="table table--compact">
        <thead>
          <tr>
            <th scope="col">类别</th>
            <th scope="col">数量</th>
            <th scope="col">命中状态</th>
            <th scope="col">数量</th>
          </tr>
        </thead>
        <tbody>
          {rows.map(([label, value], index) => (
            <tr key={label}>
              <td>{label}</td>
              <td>{value}</td>
              <td>{breakdown[index]?.[0] ?? ''}</td>
              <td>{breakdown[index]?.[1] ?? ''}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="muted">
        规则覆盖：加载 {get('rules_loaded')} 条，实际评估 {get('rules_evaluated')}{' '}
        条。命中状态四类不互斥，不可相加；eligible 含依赖清单（manifests 单列）。
        不支持的语言与解析失败单独列出，不计入扫描成功；
        <strong>未发现密码调用不代表代码中不存在密码学</strong>。
      </p>
      <h4>符号、调用与传播统计</h4>
      <p className="muted">
        以下数字直接取自本次扫描记录，与 API、CLI 和报告同源；旧扫描未记录时显示“—”。
      </p>
      <table className="table table--compact">
        <thead>
          <tr>
            <th scope="col">指标</th>
            <th scope="col">数量</th>
            <th scope="col">按语言</th>
            <th scope="col">数量</th>
          </tr>
        </thead>
        <tbody>
          <tr>
            <td>符号总数</td>
            <td>{optional('symbols_total')}</td>
            <td>Python / C</td>
            <td>
              {optional('symbols_python')} / {optional('symbols_c')}
            </td>
          </tr>
          <tr>
            <td>调用点总数</td>
            <td>{optional('call_sites_total')}</td>
            <td>C++ / Java</td>
            <td>
              {optional('symbols_cpp')} / {optional('symbols_java')}
            </td>
          </tr>
          <tr>
            <td>resolved</td>
            <td>{optional('call_sites_resolved')}</td>
            <td>Python / C 解析</td>
            <td>
              {optional('calls_python_resolved')} / {optional('calls_c_resolved')}
            </td>
          </tr>
          <tr>
            <td>ambiguous</td>
            <td>{optional('call_sites_ambiguous')}</td>
            <td>C++ / Java 解析</td>
            <td>
              {optional('calls_cpp_resolved')} / {optional('calls_java_resolved')}
            </td>
          </tr>
          <tr>
            <td>unresolved</td>
            <td>{optional('call_sites_unresolved')}</td>
            <td>调用图边</td>
            <td>{optional('call_graph_edges')}</td>
          </tr>
          <tr>
            <td>external</td>
            <td>{optional('call_sites_external')}</td>
            <td>传播事实（唯一 / 冲突）</td>
            <td>
              {optional('flow_facts_unique')} / {optional('flow_facts_conflict')}
            </td>
          </tr>
        </tbody>
      </table>
      <BenchmarkNote />
    </section>
  );
}

/** Benchmark coverage status from `GET /api/benchmark` — the same packaged
 * snapshot the JSON/HTML/SARIF reports embed as `coverage.benchmark`. */
function BenchmarkNote() {
  const loader = useCallback(() => api.benchmark(), []);
  const { data, error } = useAsync(loader);
  if (error) {
    return <p className="muted">benchmark 覆盖状态：不可用（{error}）。</p>;
  }
  if (!data) {
    return <p className="muted">benchmark 覆盖状态：加载中…</p>;
  }
  const parts = Object.entries(data.splits).map(
    ([name, split]) =>
      `${name} ${split.samples} 样本 / ${split.crypto_sites} crypto 调用点，` +
      `confirmed recall ${split.confirmed_recall.numerator}/${split.confirmed_recall.denominator}，` +
      `precision ${split.confirmed_precision.numerator}/${split.confirmed_precision.denominator}`,
  );
  return (
    <p className="muted">
      benchmark 覆盖（归档快照，{data.corpus.kind} / {data.review}）：{parts.join('；')}。来源{' '}
      <span className="mono">{data.generated_from}</span>；不是每次扫描的实时测量。
    </p>
  );
}

function EntryTable({ entries }: { readonly entries: ScanEntries }) {
  const items = entries.items;
  const excluded = items.filter((item) => item.entry_type === 'excluded_dir').length;

  return (
    <div className="entries">
      <p className="muted">
        本页 {items.length} 条（筛选后共 {entries.matched} 条，全部 {entries.total} 条； 其中{' '}
        {excluded} 个被排除目录）
      </p>
      {items.length === 0 ? (
        <EmptyBlock>这次扫描没有记录到任何源文件或清单文件。</EmptyBlock>
      ) : (
        <table className="table table--compact">
          <thead>
            <tr>
              <th scope="col">路径</th>
              <th scope="col">类型</th>
              <th scope="col">语言</th>
              <th scope="col">字节</th>
              <th scope="col">说明</th>
            </tr>
          </thead>
          <tbody>
            {items.map((item) => (
              <tr key={`${item.entry_type}:${item.path}`}>
                <td className="mono cell__path">{item.path}</td>
                <td>{item.entry_type}</td>
                <td>{item.language ?? '—'}</td>
                <td>{item.size_bytes ?? '—'}</td>
                <td className="muted">{item.reason ?? '—'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}

function parameterText(parameter: Finding['parameters'][number]): string {
  if (parameter.value !== null) return `${parameter.name}=${String(parameter.value)}`;
  return `${parameter.name}: unknown（${parameter.unknown_reason ?? '未提供原因'}）`;
}

function FindingTable({ findings }: { readonly findings: ScanFindings }) {
  return (
    <section className="entries" aria-labelledby="findings-heading">
      <p className="muted" id="findings-heading">
        本页 {findings.items.length} / 筛选后 {findings.matched} 条 / 全部 {findings.total} 条
      </p>
      <p className="muted">{findings.limitation}</p>
      {findings.items.length === 0 ? (
        <EmptyBlock>本次扫描没有记录到密码 API 或语义命中。</EmptyBlock>
      ) : (
        <table className="table table--compact">
          <thead>
            <tr>
              <th scope="col">位置</th>
              <th scope="col">算法 / 用途 / 操作</th>
              <th scope="col">参数</th>
              <th scope="col">证据与状态</th>
              <th scope="col">依据与限制</th>
            </tr>
          </thead>
          <tbody>
            {findings.items.map((finding) => (
              <tr key={finding.finding_id}>
                <td className="mono cell__path">
                  {finding.location.path}:{finding.location.line_start}
                  <div className="muted">{finding.symbol}</div>
                </td>
                <td>
                  <strong>{finding.algorithm}</strong> / {finding.usage} / {finding.operation}
                  {finding.unknown_fields.length > 0 ? (
                    <div className="cell__warn">unknown: {finding.unknown_fields.join(', ')}</div>
                  ) : null}
                </td>
                <td>
                  {finding.parameters.length === 0
                    ? '—'
                    : finding.parameters.map(parameterText).join('；')}
                </td>
                <td>
                  {finding.confidence_level} · {finding.finding_status} · {finding.review_status}
                  <div className="muted">{finding.evidence_types.join(' + ')}</div>
                </td>
                <td>
                  <details>
                    <summary>展开</summary>
                    <ul className="list">
                      {finding.semantic_basis.map((reason) => (
                        <li key={reason}>{reason}</li>
                      ))}
                      {finding.limitations.map((message) => (
                        <li key={message}>{message}</li>
                      ))}
                    </ul>
                  </details>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}
