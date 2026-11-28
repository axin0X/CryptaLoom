import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { api } from '../api';
import { ProjectScopeProvider } from '../project-scope';
import type { AssetList, CryptoAsset, Project } from '../types';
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

  it('batch rejection overwrites review decisions only after confirmation', async () => {
    vi.spyOn(api.projects, 'list').mockResolvedValue([]);
    vi.spyOn(api.assets, 'list').mockResolvedValue(ASSETS);
    const review = vi
      .spyOn(api.assets, 'review')
      .mockResolvedValue({ updated: 1, items: [JAVA_ASSET] });
    const confirm = vi.spyOn(window, 'confirm').mockReturnValue(false);

    render(<Assets />);

    const row = (await screen.findByText('aes')).closest('tr');
    if (!row) throw new Error('Java asset row not rendered');
    fireEvent.click(within(row).getByRole('checkbox'));
    fireEvent.click(screen.getByRole('button', { name: '批量驳回' }));
    expect(confirm).toHaveBeenCalledOnce();
    expect(review).not.toHaveBeenCalled();

    confirm.mockReturnValue(true);
    fireEvent.click(screen.getByRole('button', { name: '批量驳回' }));
    await waitFor(() => expect(review).toHaveBeenCalledWith(['ast_java_keygen'], 'rejected'));
  });

  it('adopts a deep-link project into the shared scope on mount', async () => {
    const project: Project = {
      project_id: 'prj_java',
      name: 'java-demo',
      root_path: 'C:/repo/java-demo',
      created_at: '2026-11-28T00:00:00Z',
      updated_at: '2026-11-28T00:00:00Z',
      scan_config: {
        excluded_dirs: [],
        enabled_languages: [],
        analyzers: {},
        max_file_size_bytes: 2097152,
        max_depth: 64,
        follow_symlinks: false,
        respect_gitignore: true,
      },
      platform_info: null,
      is_fixture: false,
    };
    window.location.hash = '#/assets?project=prj_java';
    vi.spyOn(api.projects, 'list').mockResolvedValue([project]);
    vi.spyOn(api.assets, 'list').mockResolvedValue(ASSETS);

    render(
      <ProjectScopeProvider>
        <Assets />
      </ProjectScopeProvider>,
    );

    const select = await screen.findByLabelText('资产项目');
    await waitFor(() => expect(select).toHaveValue('prj_java'));
    window.location.hash = '';
  });
});
