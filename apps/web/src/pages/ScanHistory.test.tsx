import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { ScanHistory } from './ScanHistory';
import type { BenchmarkStatus, CbomEnvelope, ScanEntries, ScanFindings, ScanRun } from '../types';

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
  counts: { source: 6, manifest: 1 },
  items: [],
  limit: 200,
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
  generated_from: 'docs/reports/benchmarks/v1.1.7-after.json',
  engine_version: '1.1.0',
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
  const fetchMock = vi.fn((input: RequestInfo | URL) => {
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
    [/\/api\/scans\?/, { body: [scan] }],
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
