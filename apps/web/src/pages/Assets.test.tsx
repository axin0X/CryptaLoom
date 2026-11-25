import { render, screen, within } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { api } from '../api';
import type { AssetList, CryptoAsset } from '../types';
import { Assets } from './Assets';

const JAVA_ASSET: CryptoAsset = {
  asset_id: 'ast_java_keygen',
  project_id: 'prj_java',
  algorithm_id: 'aes',
  usage_type: 'key_generation',
  operation: 'key_generation',
  parameters: { direction: 'generate' },
  component_id: null,
  library_id: 'java.jca',
  protocol_id: null,
  source_locations: [{ path: 'src/App.java', line_start: 42, line_end: 42 }],
  confidence_level: 'C2',
  finding_status: 'confirmed_static',
  review_status: 'unreviewed',
  first_seen_scan_id: 'scn_java',
  last_seen_scan_id: 'scn_java',
  finding_count: 1,
  unknown_fields: [],
  limitations: ['静态分析无法证明运行时执行'],
  is_current: true,
};

const ASSETS: AssetList = {
  project_id: null,
  total: 1,
  matched: 1,
  items: [JAVA_ASSET],
  limit: 10,
  offset: 0,
  summary: {
    total: 1,
    current_total: 1,
    historical_total: 0,
    stale_total: 0,
    needs_review: 1,
    unreviewed: 1,
    by_algorithm: { aes: 1 },
    by_usage: { key_generation: 1 },
    by_operation: { key_generation: 1 },
    by_library: { 'java.jca': 1 },
    by_confidence: { C2: 1 },
    by_finding_status: { confirmed_static: 1 },
    by_review_status: { unreviewed: 1 },
  },
  limitation: '命中是静态分析结果，不代表运行时执行',
};

describe('Assets Java rows', () => {
  afterEach(() => vi.restoreAllMocks());

  it('renders Java key_generation assets and filters without enum assumptions', async () => {
    vi.spyOn(api.projects, 'list').mockResolvedValue([]);
    vi.spyOn(api.assets, 'list').mockResolvedValue(ASSETS);

    render(<Assets />);

    const row = (await screen.findByText('aes')).closest('tr');
    expect(row).not.toBeNull();
    if (!row) throw new Error('Java asset row not rendered');
    expect(within(row).getByText('key_generation / key_generation')).toBeInTheDocument();
    expect(within(row).getByText('java.jca')).toBeInTheDocument();
    const usageFilter = screen.getByLabelText('按用途筛选');
    expect(usageFilter).toHaveValue('');
    expect(
      within(usageFilter).getByRole('option', { name: 'key_generation（1）' }),
    ).toBeInTheDocument();
  });
});
