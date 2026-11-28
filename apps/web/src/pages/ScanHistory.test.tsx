import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { ScanHistory } from './ScanHistory';
import type {
  BenchmarkStatus,
  CbomEnvelope,
  ScanEntries,
  ScanFindings,
  ScanPage,
  ScanRun,
} from '../types';

const requestUrl = (input: RequestInfo | URL) =>
  typeof input === 'string' ? input : input instanceof URL ? input.href : input.url;

const SCAN: ScanRun = {
  scan_id: 'scn_0123456789abcdef01234567',
  project_id: 'prj_0123456789abcdef01234567',
  status: 'partial',
  started_at: '2026-11-23T09:00:00+00:00',
  finished_at: '2026-11-23T09:00:02+00:00',
  scanner_version: '1.2.0',
  summary: {
    files_scanned: 8,
    bytes_scanned: 4096,
    files_analyzed: 6,
    files_parsed: 5,
    files_parse_failed: 1,
    files_unsupported: 1,
    files_skipped: 0,
    files_manifest: 1,
    dirs_excluded: 2,
    dirs_gitignored: 1,
    files_ignored: 3,
    files_gitignored: 4,
    entries_dropped_files: 5,
    entries_dropped_dirs: 1,
    source_files_dropped: 4,
    depth_limited_dirs: 2,
    errors: 0,
    findings_confirmed: 3,
    findings_candidate: 1,
    findings_unknown: 1,
    findings_degraded: 0,
    rules_loaded: 143,
    rules_evaluated: 41,
    symbols_total: 33,
    symbols_python: 20,
    symbols_c: 5,
    symbols_cpp: 4,
    symbols_java: 4,
    call_sites_total: 12,
    call_sites_resolved: 8,
    call_sites_ambiguous: 1,
    call_sites_unresolved: 2,
    call_sites_external: 1,
    calls_python_resolved: 6,
    calls_c_resolved: 1,
    calls_cpp_resolved: 1,
    calls_java_resolved: 0,
    call_graph_edges: 8,
    flow_facts_unique: 2,
    flow_facts_conflict: 0,
  },
  errors: [],
  warnings: ['entry limit reached (20000); further entries are counted but not stored'],
  scope: {
    scanned_paths: [],
    excluded_paths: [],
    languages: ['python', 'c'],
    file_count: 8,
    total_bytes: 4096,
    truncated: true,
  },
};

const ENTRIES: ScanEntries = {
  scan_id: SCAN.scan_id,
  total: 7,
  matched: 7,
  counts: { source: 6, manifest: 1 },
  items: [],
  limit: 200,
  offset: 0,
};

const SCAN_PAGE: ScanPage = {
  total: 1,
  matched: 1,
  items: [{ ...SCAN, deletable: true, delete_block_reason: null }],
  limit: 50,
  offset: 0,
};

const FINDINGS: ScanFindings = {
  scan_id: SCAN.scan_id,
  total: 0,
  matched: 0,
  counts: {},
  items: [],
  limitation: '命中是静态分析结果，不代表运行时执行',
};

const METRIC = (numerator: number, denominator: number) => ({
  numerator,
  denominator,
  value: denominator === 0 ? null : numerator / denominator,
});

const BENCHMARK: BenchmarkStatus = {
  schema: 'cryptaloom.benchmark-status/v1',
  generated_from: 'benchmarks/runs/v1.2-quality-after.json',
  engine_version: '1.2.0',
  review: 'single_review',
  corpus: { kind: 'synthetic', license: 'Apache-2.0' },
  languages: ['python', 'c', 'cpp'],
  splits: {
    development: {
      samples: 14,
      annotated_sites: 153,
      crypto_sites: 118,
      parse_coverage: METRIC(13, 14),
      confirmed_recall: METRIC(102, 118),
      candidate_inclusive_recall: METRIC(108, 118),
      confirmed_precision: METRIC(102, 102),
      semantic_accuracy: METRIC(91, 91),
      library_attribution_accuracy: METRIC(108, 108),
    },
    heldout: {
      samples: 8,
      annotated_sites: 70,
      crypto_sites: 60,
      parse_coverage: METRIC(8, 8),
      confirmed_recall: METRIC(42, 60),
      candidate_inclusive_recall: METRIC(47, 60),
      confirmed_precision: METRIC(42, 42),
      semantic_accuracy: METRIC(42, 42),
      library_attribution_accuracy: METRIC(47, 47),
    },
  },
  note: '合成语料、单人复核的最新归档快照，不是每次扫描的实时测量。',
};

interface Stub {
  readonly status?: number;
  readonly body: unknown;
}

function jsonResponse({ status = 200, body }: Stub) {
  return {
    ok: status < 400,
    status,
    statusText: status === 200 ? 'OK' : 'Error',
    json: () => Promise.resolve(body),
  } as unknown as Response;
}

function installFetch(routes: Array<[RegExp, Stub]>) {
  const fetchMock = vi.fn((input: RequestInfo | URL, _init?: RequestInit) => {
    const url = typeof input === 'string' ? input : input instanceof URL ? input.href : input.url;
    for (const [pattern, stub] of routes) {
      if (pattern.test(url)) return Promise.resolve(jsonResponse(stub));
    }
    return Promise.reject(new Error(`unexpected request: ${url}`));
  });
  vi.stubGlobal('fetch', fetchMock);
  return fetchMock;
}

function detailRoutes(scan: ScanRun): Array<[RegExp, Stub]> {
  return [
    [
      /\/api\/scans\/page/,
      { body: { ...SCAN_PAGE, items: [{ ...scan, deletable: true, delete_block_reason: null }] } },
    ],
    [/\/api\/scans\/[^/]+\/entries/, { body: ENTRIES }],
    [/\/api\/scans\/[^/]+\/findings/, { body: FINDINGS }],
    [/\/api\/scans\/[^/]+$/, { body: scan }],
    [/\/api\/benchmark$/, { body: BENCHMARK }],
  ];
}

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe('ScanHistory coverage statistics', () => {
  it('shows the truncated row, per-source truncation counts and manifest split', async () => {
    installFetch(detailRoutes(SCAN));
    render(<ScanHistory />);
    fireEvent.click(await screen.findByRole('button', { name: '详情' }));

    await waitFor(() => {
      expect(screen.getByText('truncated（截断）')).toBeInTheDocument();
    });
    expect(screen.getByText('manifests（依赖清单，未解析）')).toBeInTheDocument();
    expect(screen.getByText('excluded dirs（排除目录）')).toBeInTheDocument();
    expect(screen.getByText('excluded files（忽略文件）')).toBeInTheDocument();
    expect(screen.getByText('条目上限丢弃源文件数')).toBeInTheDocument();
    expect(screen.getByText('max_depth 剪枝目录数')).toBeInTheDocument();
    expect(screen.getByText('符号、调用与传播统计')).toBeInTheDocument();
    const symbolsRow = screen.getByText('符号总数').closest('tr');
    expect(symbolsRow).toHaveTextContent('33');
    const callsRow = screen.getByText('调用点总数').closest('tr');
    expect(callsRow).toHaveTextContent('12');
    const externalRow = screen.getByText('external').closest('tr');
    expect(externalRow).toHaveTextContent('1');
    const graphEdgesRow = screen.getByText('调用图边').closest('tr');
    expect(graphEdgesRow).toHaveTextContent('8');
    // The truncated row reflects scope.truncated, and the dropped-source
    // count comes from the summary (4), not a fabricated number.
    const truncatedRow = screen.getByText('truncated（截断）').closest('tr');
    expect(truncatedRow).toHaveTextContent('是');
    const droppedRow = screen.getByText('条目上限丢弃源文件数').closest('tr');
    expect(droppedRow).toHaveTextContent('4');
    expect(screen.getByText(/命中状态四类不互斥，不可相加/)).toBeInTheDocument();
  });

  it('renders the benchmark coverage snapshot from /api/benchmark', async () => {
    installFetch(detailRoutes(SCAN));
    render(<ScanHistory />);
    fireEvent.click(await screen.findByRole('button', { name: '详情' }));

    await waitFor(() => {
      expect(screen.getByText(/benchmark 覆盖（归档快照/)).toBeInTheDocument();
    });
    expect(screen.getByText(/confirmed recall 102\/118/)).toBeInTheDocument();
    expect(screen.getByText(/confirmed recall 42\/60/)).toBeInTheDocument();
    expect(screen.getByText(/single_review/)).toBeInTheDocument();
  });

  it('shows "not recorded" for counters missing from old scans', async () => {
    const oldSummary = { ...SCAN.summary };
    delete oldSummary.files_manifest;
    delete oldSummary.source_files_dropped;
    delete oldSummary.depth_limited_dirs;
    const oldScan: ScanRun = { ...SCAN, summary: oldSummary, scope: null };
    installFetch(detailRoutes(oldScan));
    render(<ScanHistory />);
    fireEvent.click(await screen.findByRole('button', { name: '详情' }));

    await waitFor(() => {
      expect(screen.getByText('manifests（依赖清单，未解析）')).toBeInTheDocument();
    });
    const manifestRow = screen.getByText('manifests（依赖清单，未解析）').closest('tr');
    expect(manifestRow).toHaveTextContent('—');
    const droppedRow = screen.getByText('条目上限丢弃源文件数').closest('tr');
    expect(droppedRow).toHaveTextContent('—');
    const truncatedRow = screen.getByText('truncated（截断）').closest('tr');
    expect(truncatedRow).toHaveTextContent('—');
  });
});

describe('ScanHistory pagination and deletion', () => {
  it('requests the next page instead of keeping the list fixed at 100', async () => {
    const fetchMock = installFetch([
      [
        /\/api\/scans\/page\?.*offset=50/,
        {
          body: {
            total: 120,
            matched: 120,
            items: [{ ...SCAN, deletable: true, delete_block_reason: null }],
            limit: 50,
            offset: 50,
          },
        },
      ],
      [
        /\/api\/scans\/page\?.*offset=0/,
        {
          body: {
            total: 120,
            matched: 120,
            items: [{ ...SCAN, deletable: false, delete_block_reason: '最新扫描保留' }],
            limit: 50,
            offset: 0,
          },
        },
      ],
    ]);
    render(<ScanHistory />);
    await screen.findByText('共 120 条 · 第 1/3 页');
    fireEvent.click(screen.getByRole('button', { name: '下一页' }));

    await waitFor(() =>
      expect(
        fetchMock.mock.calls.some(([input]) => {
          const url = requestUrl(input);
          return url.includes('/api/scans/page') && url.includes('offset=50');
        }),
      ).toBe(true),
    );
    expect(await screen.findByText('共 120 条 · 第 2/3 页')).toBeInTheDocument();
  });

  it('keeps the baseline row disabled and deletes only an eligible older run', async () => {
    const latest = {
      ...SCAN,
      scan_id: 'scn_999999999999999999999999',
      status: 'completed' as const,
      deletable: false,
      delete_block_reason: '这是项目最新一次产生资产基线的扫描；先重新扫描，再删除旧记录',
    };
    const older = {
      ...SCAN,
      scan_id: 'scn_888888888888888888888888',
      deletable: true,
      delete_block_reason: null,
    };
    const fetchMock = installFetch([
      [
        /\/api\/scans\/page/,
        {
          body: {
            total: 2,
            matched: 2,
            items: [latest, older],
            limit: 50,
            offset: 0,
          },
        },
      ],
      [/\/api\/scans\/scn_888888888888888888888888$/, { status: 204, body: null }],
    ]);
    vi.spyOn(window, 'confirm').mockReturnValue(true);

    render(<ScanHistory />);
    await screen.findByText('共 2 条 · 第 1/1 页');
    const latestRow = screen.getByText('scn_9999999999').closest('tr') as HTMLTableRowElement;
    const olderRow = screen.getByText('scn_8888888888').closest('tr') as HTMLTableRowElement;
    expect(within(latestRow).getByRole('button', { name: '删除' })).toBeDisabled();
    expect(within(latestRow).getByText(latest.delete_block_reason)).toBeVisible();
    fireEvent.click(within(olderRow).getByRole('button', { name: '删除' }));

    expect(await screen.findByText('扫描记录已删除。')).toBeInTheDocument();
    expect(
      fetchMock.mock.calls.some(([input, init]) => {
        const url = requestUrl(input);
        return url.endsWith('/api/scans/scn_888888888888888888888888') && init?.method === 'DELETE';
      }),
    ).toBe(true);
  });
});

const CBOM: CbomEnvelope = {
  bom: { bomFormat: 'CycloneDX', specVersion: '1.7', version: 1 },
  warnings: [
    {
      code: 'security_level_not_derived',
      message: 'classicalSecurityLevel / nistQuantumSecurityLevel 已省略。',
      count: 1,
    },
    { code: 'unmapped_curve', message: '曲线 weird-curve 未命中官方枚举。', count: 2 },
  ],
  summary: {
    spec_version: '1.7',
    exporter_version: '1.2.0',
    components_total: 5,
    cryptographic_assets: 3,
    library_components: 1,
    dependencies: 1,
    completeness: 'incomplete',
    warnings_total: 3,
    warning_codes: ['security_level_not_derived', 'unmapped_curve'],
    reserved_asset_types_not_emitted: ['certificate', 'protocol', 'related-crypto-material'],
  },
  schema: {
    spec_version: '1.7',
    schema_tag: '1.7.2',
    source: 'https://github.com/CycloneDX/specification/tree/1.7.2/schema',
    sha256: { 'bom-1.7.schema.json': 'abc' },
  },
};

describe('ScanHistory CBOM export panel', () => {
  it('shows the export summary, warnings and download link from the API envelope', async () => {
    installFetch([...detailRoutes(SCAN), [/\/api\/scans\/[^/]+\/cbom/, { body: CBOM }]]);
    render(<ScanHistory />);
    fireEvent.click(await screen.findByRole('button', { name: '详情' }));
    fireEvent.click(screen.getByRole('button', { name: 'CBOM 导出' }));

    await waitFor(() => {
      expect(
        screen.getByText(
          (_content, element) =>
            element?.tagName === 'DD' &&
            /3 个资产 · 1 个库组件 · 1 条依赖/.test(element.textContent ?? ''),
        ),
      ).toBeInTheDocument();
    });
    // Numbers come from the envelope, never hardcoded by the UI.
    expect(screen.getByText(/官方 Schema tag 1\.7\.2/)).toBeInTheDocument();
    expect(screen.getByText(/不完整（partial 或存在截断）/)).toBeInTheDocument();
    expect(screen.getByText('security_level_not_derived')).toBeInTheDocument();
    expect(screen.getByText('unmapped_curve')).toBeInTheDocument();
    expect(screen.getByText(/本版本不产出/)).toBeInTheDocument();
    const download = screen.getByRole('link', { name: '下载 CBOM 文件' });
    expect(download).toHaveAttribute('href', `/api/scans/${SCAN.scan_id}/report?format=cbom`);
  });

  it('surfaces an export error instead of placeholder statistics', async () => {
    installFetch([
      ...detailRoutes(SCAN),
      [/\/api\/scans\/[^/]+\/cbom/, { status: 500, body: { detail: 'schema validation failed' } }],
    ]);
    render(<ScanHistory />);
    fireEvent.click(await screen.findByRole('button', { name: '详情' }));
    fireEvent.click(screen.getByRole('button', { name: 'CBOM 导出' }));

    await waitFor(() => {
      expect(screen.getByText(/schema validation failed/)).toBeInTheDocument();
    });
    expect(screen.queryByRole('link', { name: '下载 CBOM 文件' })).not.toBeInTheDocument();
  });
});
