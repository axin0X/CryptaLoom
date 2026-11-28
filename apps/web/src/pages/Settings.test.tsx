import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { Settings } from './Settings';
import type { Health, ScanConfig } from '../types';

const requestUrl = (input: RequestInfo | URL) =>
  typeof input === 'string' ? input : input instanceof URL ? input.href : input.url;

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
  const fetchMock = vi.fn((input: RequestInfo | URL, _init?: RequestInit) => {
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

  it('reports a cancelled quit when the desktop bridge declines', async () => {
    const quit = vi.fn(() => Promise.resolve(false));
    Object.defineProperty(window, 'cryptaloomDesktop', {
      configurable: true,
      value: { quit },
    });
    vi.spyOn(window, 'confirm').mockReturnValue(true);
    installRoutes();

    render(<Settings theme="light" onThemeChange={vi.fn()} />);
    fireEvent.click(await screen.findByRole('button', { name: '退出桌面应用' }));

    expect(await screen.findByText(/已取消退出/)).toBeInTheDocument();
  });

  it('restores from an uploaded snapshot and shows the pre-restore guarantee', async () => {
    const fetchMock = installRoutes((url) =>
      url.includes('/api/admin/restore?confirm=true')
        ? response({
            ok: true,
            detail: 'database restored from uploaded backup',
            pre_restore_path: 'C:/data/backups/pre-restore-1.db',
            schema_version: 9,
            recovered_scans: [],
          })
        : undefined,
    );
    const confirm = vi.spyOn(window, 'confirm').mockReturnValue(true);

    render(<Settings theme="light" onThemeChange={vi.fn()} />);
    await screen.findByRole('button', { name: '从备份恢复' });
    const input = document.querySelector('input[type="file"]') as HTMLInputElement;
    const file = new File(['SQLite format 3'], 'cryptaloom.sqlite3', {
      type: 'application/vnd.sqlite3',
    });
    fireEvent.change(input, { target: { files: [file] } });

    expect(
      await screen.findByText(/database restored from uploaded backup；schema v9/),
    ).toBeInTheDocument();
    expect(confirm).toHaveBeenCalledWith(expect.stringContaining('pre-restore'));
    const restoreCall = fetchMock.mock.calls.find(([url]) =>
      requestUrl(url).includes('/api/admin/restore?confirm=true'),
    );
    expect(restoreCall?.[1]).toMatchObject({ method: 'POST' });
    expect((restoreCall?.[1] as RequestInit).headers).toEqual({
      'Content-Type': 'application/octet-stream',
    });
  });

  it('shows desktop runtime versions and distinguishes an external backend', async () => {
    const runtimeInfo = vi.fn(() =>
      Promise.resolve({ appVersion: '1.2.0', backendOwned: false, port: 8765 }),
    );
    const showAbout = vi.fn(() => Promise.resolve(true));
    const openHelp = vi.fn(() => Promise.resolve(true));
    const checkUpdates = vi.fn(() => Promise.resolve(true));
    Object.defineProperty(window, 'cryptaloomDesktop', {
      configurable: true,
      value: {
        quit: vi.fn(() => Promise.resolve(true)),
        platform: 'win32',
        versions: { electron: '45.5.0', chrome: '140.0.0', node: '22.23.2' },
        runtimeInfo,
        showAbout,
        openHelp,
        checkUpdates,
      },
    });
    installRoutes();
    const confirm = vi.spyOn(window, 'confirm').mockReturnValue(true);

    render(<Settings theme="light" onThemeChange={vi.fn()} />);
    expect(await screen.findByText(/1\.2\.0 · Electron 45\.5\.0/)).toBeInTheDocument();
    expect(screen.getByText(/Node 22\.23\.2 · win32 · 复用外部本地服务/)).toBeInTheDocument();
    expect(screen.getByText(/退出桌面不会停止它/)).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: '关于' }));
    fireEvent.click(screen.getByRole('button', { name: '使用帮助' }));
    fireEvent.click(screen.getByRole('button', { name: '检查更新' }));
    expect(showAbout).toHaveBeenCalled();
    expect(openHelp).toHaveBeenCalled();
    expect(checkUpdates).toHaveBeenCalled();

    fireEvent.click(screen.getByRole('button', { name: '退出桌面应用' }));
    await waitFor(() =>
      expect(confirm).toHaveBeenCalledWith(expect.stringContaining('退出桌面不会停止它')),
    );
  });
});
