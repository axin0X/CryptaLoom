import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { Settings } from './Settings';
import type { Health, ScanConfig } from '../types';

const CONFIG: ScanConfig = {
  excluded_dirs: [],
  enabled_languages: [],
  analyzers: {},
  max_file_size_bytes: 2 * 1024 * 1024,
  max_depth: 64,
  follow_symlinks: false,
  respect_gitignore: true,
};

const HEALTH: Health = {
  status: 'ok',
  service: 'cryptaloom',
  version: '1.2.0',
  py_version: '3.14.0',
  platform: 'Windows',
  data_dir: 'C:/data',
  db_path: 'C:/data/cryptaloom.sqlite3',
  schema_version: 7,
};

function response(body: unknown): Response {
  return {
    ok: true,
    status: 200,
    statusText: 'OK',
    json: () => Promise.resolve(body),
  } as unknown as Response;
}

function installRoutes(extra?: (url: string) => Response | undefined) {
  const fetchMock = vi.fn((input: RequestInfo | URL) => {
    const url = typeof input === 'string' ? input : input instanceof URL ? input.href : input.url;
    if (url.endsWith('/api/health')) return Promise.resolve(response(HEALTH));
    if (url.endsWith('/api/settings'))
      return Promise.resolve(response({ values: { default_scan_config: CONFIG } }));
    const other = extra?.(url);
    if (other) return Promise.resolve(other);
    return Promise.reject(new Error(`unexpected request: ${url}`));
  });
  vi.stubGlobal('fetch', fetchMock);
  return fetchMock;
}

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
  delete (window as Window & { cryptaloomDesktop?: unknown }).cryptaloomDesktop;
  delete (URL as unknown as { createObjectURL?: unknown }).createObjectURL;
  delete (URL as unknown as { revokeObjectURL?: unknown }).revokeObjectURL;
});

describe('Settings data safety', () => {
  it('downloads a backup blob before destructive actions', async () => {
    const blob = new Blob(['SQLite format 3'], { type: 'application/vnd.sqlite3' });
    installRoutes((url) =>
      url.endsWith('/api/admin/backup')
        ? ({
            ok: true,
            status: 200,
            statusText: 'OK',
            blob: () => Promise.resolve(blob),
          } as unknown as Response)
        : undefined,
    );
    Object.defineProperty(URL, 'createObjectURL', {
      configurable: true,
      value: vi.fn(() => 'blob:cryptaloom-backup'),
    });
    Object.defineProperty(URL, 'revokeObjectURL', {
      configurable: true,
      value: vi.fn(),
    });
    const click = vi
      .spyOn(HTMLAnchorElement.prototype, 'click')
      .mockImplementation(() => undefined);

    render(<Settings theme="light" onThemeChange={vi.fn()} />);
    fireEvent.click(await screen.findByRole('button', { name: '下载数据备份' }));

    expect(await screen.findByText(/备份已下载/)).toBeInTheDocument();
    expect(click).toHaveBeenCalled();
  });

  it('asks for confirmation and exits through the desktop bridge', async () => {
    const quit = vi.fn(() => Promise.resolve(true));
    Object.defineProperty(window, 'cryptaloomDesktop', {
      configurable: true,
      value: { quit },
    });
    const confirm = vi.spyOn(window, 'confirm').mockReturnValue(true);
    installRoutes();

    render(<Settings theme="light" onThemeChange={vi.fn()} />);
    fireEvent.click(await screen.findByRole('button', { name: '退出桌面应用' }));

    await waitFor(() => expect(quit).toHaveBeenCalledTimes(1));
    expect(confirm).toHaveBeenCalledWith(expect.stringContaining('退出 CryptaLoom 桌面应用'));
  });
});
