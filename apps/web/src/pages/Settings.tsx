import { useCallback, useRef, useState } from 'react';
import { api } from '../api';
import { ScanConfigFields } from '../components/ScanConfigFields';
import { ErrorBlock, LoadingBlock } from '../components/StateBlock';
import { StageNotice } from '../components/StageNotice';
import { getDesktopBridge } from '../desktop';
import { useAsync } from '../hooks/useAsync';
import type { ScanConfig } from '../types';

export function Settings({
  theme,
  onThemeChange,
}: {
  readonly theme: 'light' | 'dark';
  readonly onThemeChange: (theme: 'light' | 'dark') => void;
}) {
  const loader = useCallback(async () => {
    const bridge = getDesktopBridge();
    const [health, settings, runtime] = await Promise.all([
      api.health(),
      api.settings.get(),
      bridge?.runtimeInfo ? bridge.runtimeInfo().catch(() => null) : Promise.resolve(null),
    ]);
    return { health, config: settings.values.default_scan_config, runtime };
  }, []);
  const { data, error, loading, reload } = useAsync(loader);

  // The draft is only created on the first edit; until then the server value
  // is rendered directly. Keeping it derived avoids copying props into state
  // inside an effect, which React 19 flags as a cascading render.
  const [draft, setDraft] = useState<ScanConfig | null>(null);
  const [message, setMessage] = useState<{ kind: 'ok' | 'error'; text: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const [copied, setCopied] = useState(false);
  const [restoreName, setRestoreName] = useState('');
  const restoreInput = useRef<HTMLInputElement>(null);
  const desktopBridge = getDesktopBridge();
  const isDesktop = Boolean(desktopBridge?.quit);
  const runtime = data?.runtime ?? null;
  const backendOwned = runtime?.backendOwned;

  const save = async () => {
    const payload = draft ?? data?.config;
    if (!payload) return;
    setBusy(true);
    setMessage(null);
    try {
      await api.settings.put('default_scan_config', payload);
      setMessage({ kind: 'ok', text: '已保存。新添加的项目会使用这份默认配置。' });
      reload();
    } catch (error_) {
      setMessage({ kind: 'error', text: (error_ as Error).message });
    } finally {
      setBusy(false);
    }
  };

  const copyDataDir = async () => {
    if (!data) return;
    try {
      await navigator.clipboard.writeText(data.health.data_dir);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 2000);
    } catch {
      setMessage({ kind: 'error', text: '无法访问剪贴板；请手动复制数据目录。' });
    }
  };

  const downloadBackup = async () => {
    setBusy(true);
    setMessage(null);
    try {
      const blob = await api.admin.backup();
      const stamp = new Date().toISOString().replaceAll(/[:.]/g, '-').slice(0, 19);
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement('a');
      anchor.href = url;
      anchor.download = `cryptaloom-backup-${stamp}.sqlite3`;
      document.body.append(anchor);
      anchor.click();
      anchor.remove();
      window.setTimeout(() => URL.revokeObjectURL(url), 1_000);
      setMessage({ kind: 'ok', text: '备份已下载。请将它保存在本机受控目录。' });
    } catch (error_) {
      setMessage({ kind: 'error', text: (error_ as Error).message });
    } finally {
      setBusy(false);
    }
  };

  const restoreBackup = async (file: File) => {
    if (
      !window.confirm(
        `用备份「${file.name}」替换本机数据库？\n\n` +
          '恢复前会自动写一份 pre-restore 快照；当前项目、扫描、证据和设置会被备份内容替换。' +
          '源码文件不受影响。有排队或运行中的扫描时会被拒绝。继续？',
      )
    ) {
      if (restoreInput.current) restoreInput.current.value = '';
      return;
    }
    setRestoreName(file.name);
    setBusy(true);
    setMessage(null);
    try {
      const result = await api.admin.restore(file);
      setMessage({
        kind: 'ok',
        text: `${result.detail}；schema v${result.schema_version}。`,
      });
      reload();
    } catch (error_) {
      setMessage({ kind: 'error', text: (error_ as Error).message });
    } finally {
      setBusy(false);
      if (restoreInput.current) restoreInput.current.value = '';
    }
  };

  const chooseRestoreFile = () => {
    restoreInput.current?.click();
  };

  const clearData = async () => {
    if (
      !window.confirm(
        '这会删除本机数据库中的全部项目、扫描记录与设置（源码文件不受影响），且不会自动创建备份。请先下载备份。继续？',
      )
    ) {
      return;
    }
    setBusy(true);
    try {
      const result = await api.admin.clearData();
      setMessage({ kind: 'ok', text: result.detail });
      reload();
    } catch (error_) {
      setMessage({ kind: 'error', text: (error_ as Error).message });
    } finally {
      setBusy(false);
    }
  };

  const shutdown = async () => {
    if (isDesktop) {
      const exitNote =
        backendOwned === false
          ? '本地服务由外部 cryptaloom serve 提供，退出桌面不会停止它。'
          : backendOwned === true
            ? '本地服务由桌面壳启动，退出会一并停止它。'
            : '若本地服务由桌面壳启动，退出会一并停止它；外部服务不会被停止。';
      if (
        !window.confirm(`退出 CryptaLoom 桌面应用？\n\n${exitNote}\n\n下次可从桌面图标重新打开。`)
      ) {
        return;
      }
      setBusy(true);
      try {
        const accepted = await desktopBridge?.quit?.();
        setMessage({
          kind: 'ok',
          text: accepted === false ? '已取消退出，当前扫描会继续运行。' : '已请求退出桌面应用。',
        });
      } catch (error_) {
        setMessage({ kind: 'error', text: (error_ as Error).message });
      } finally {
        setBusy(false);
      }
      return;
    }
    if (
      !window.confirm(
        '关闭本地服务？当前页面会立即断开，需要重新运行 `cryptaloom serve` 才能继续使用。',
      )
    ) {
      return;
    }
    setBusy(true);
    try {
      await api.admin.shutdown();
      setMessage({ kind: 'ok', text: '已请求关闭服务，可以关闭此页面。' });
    } catch (error_) {
      setMessage({ kind: 'error', text: (error_ as Error).message });
    } finally {
      setBusy(false);
    }
  };

  if (loading && !data) return <LoadingBlock />;
  if (error) return <ErrorBlock message={error} onRetry={reload} />;
  if (!data) return null;

  const config = draft ?? data.config;

  return (
    <div className="page">
      <header className="page__header">
        <div className="page__heading">
          <span className="page__eyebrow">LOCAL PREFERENCES</span>
          <h1 className="page__title">设置</h1>
          <p className="page__subtitle">本地存储位置、默认扫描范围、界面主题与数据清理。</p>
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

      <StageNotice title="隐私默认值" tone="info">
        <p>
          服务默认只绑定 127.0.0.1，不上传源码或扫描结果，不启用遥测。数据库保存在下面的数据目录中，
          可随时由你删除。
        </p>
      </StageNotice>

      <section className="panel">
        <div className="panel__heading">
          <div>
            <h2 className="panel__title">界面主题</h2>
            <p className="panel__subtitle">主题只保存在本机浏览器存储中，不影响扫描或服务。</p>
          </div>
          <span className="panel__tag">外观</span>
        </div>
        <div className="theme-picker" role="group" aria-label="界面主题">
          <button
            type="button"
            className={theme === 'light' ? 'theme-card theme-card--active' : 'theme-card'}
            onClick={() => onThemeChange('light')}
            aria-pressed={theme === 'light'}
          >
            <span className="theme-card__swatch theme-card__swatch--light" aria-hidden="true" />
            <span className="theme-card__copy">
              <strong>浅色</strong>
              <small>明亮、低饱和，适合白天与投屏</small>
            </span>
          </button>
          <button
            type="button"
            className={theme === 'dark' ? 'theme-card theme-card--active' : 'theme-card'}
            onClick={() => onThemeChange('dark')}
            aria-pressed={theme === 'dark'}
          >
            <span className="theme-card__swatch theme-card__swatch--dark" aria-hidden="true" />
            <span className="theme-card__copy">
              <strong>深色</strong>
              <small>低亮度界面，适合长时间桌面工作</small>
            </span>
          </button>
        </div>
      </section>

      <section className="panel">
        <div className="panel__heading">
          <div>
            <h2 className="panel__title">运行环境</h2>
            <p className="panel__subtitle">当前本地服务与数据存储的实际位置。</p>
          </div>
          <button type="button" className="text-button" onClick={() => void copyDataDir()}>
            {copied ? '已复制' : '复制数据目录'}
          </button>
        </div>
        <dl className="facts">
          <dt>服务版本</dt>
          <dd>
            {data.health.version} · Python {data.health.py_version}
          </dd>
          {isDesktop ? (
            <>
              <dt>桌面应用</dt>
              <dd>
                {runtime?.appVersion ?? '—'} · Electron {desktopBridge?.versions?.electron ?? '—'} ·
                Chromium {desktopBridge?.versions?.chrome ?? '—'}
              </dd>
              <dt>桌面运行时</dt>
              <dd>
                Node {desktopBridge?.versions?.node ?? '—'} · {desktopBridge?.platform ?? '—'}
                {backendOwned === undefined
                  ? ''
                  : backendOwned
                    ? ' · 本地服务由桌面壳启动'
                    : ' · 复用外部本地服务'}
              </dd>
            </>
          ) : null}
          <dt>平台</dt>
          <dd>{data.health.platform}</dd>
          <dt>数据目录</dt>
          <dd className="mono">{data.health.data_dir}</dd>
          <dt>数据库</dt>
          <dd className="mono">{data.health.db_path}</dd>
          <dt>schema 版本</dt>
          <dd>v{data.health.schema_version}</dd>
        </dl>
        {isDesktop ? (
          <div className="button-row">
            <button
              type="button"
              className="button button--small"
              onClick={() => void desktopBridge?.showAbout?.()}
              disabled={!desktopBridge?.showAbout}
            >
              关于
            </button>
            <button
              type="button"
              className="button button--small"
              onClick={() => void desktopBridge?.openHelp?.()}
              disabled={!desktopBridge?.openHelp}
            >
              使用帮助
            </button>
            <button
              type="button"
              className="button button--small"
              onClick={() => void desktopBridge?.checkUpdates?.()}
              disabled={!desktopBridge?.checkUpdates}
            >
              检查更新
            </button>
            <span className="form__hint">
              安装包未签名，更新只做检查与手动下载指引，不会静默安装。
            </span>
          </div>
        ) : null}
      </section>

      <section className="panel">
        <div className="panel__heading">
          <div>
            <h2 className="panel__title">默认扫描配置</h2>
            <p className="panel__subtitle">
              只影响之后新添加的项目；已登记项目在添加时已固定自己的配置。
            </p>
          </div>
          <span className="panel__tag">新项目默认值</span>
        </div>
        <ScanConfigFields config={config} onChange={setDraft} idPrefix="settings" />
        <div className="form__actions">
          <span className="form__note">保存后只对新项目生效。</span>
          <button
            type="button"
            className="button button--primary"
            onClick={() => void save()}
            disabled={busy}
          >
            保存配置
          </button>
        </div>
      </section>

      {message ? (
        <p
          className={message.kind === 'ok' ? 'flash flash--ok' : 'flash flash--error'}
          role={message.kind === 'error' ? 'alert' : 'status'}
        >
          {message.text}
        </p>
      ) : null}

      <section className="panel panel--danger">
        <div className="panel__heading">
          <div>
            <h2 className="panel__title">数据与服务</h2>
            <p className="panel__subtitle">
              清理只删除本机数据库记录，不会修改任何被扫描项目中的文件。清理前先下载备份。
            </p>
          </div>
          <span className="panel__tag panel__tag--danger">不可撤销</span>
        </div>
        <p className="panel__note">
          备份是 SQLite
          一致性快照，包含项目、扫描、证据、评估、计划和设置。下载后请保存到本机受控目录。
          恢复只接受上传的备份文件，不读取任意服务器路径；恢复前会自动创建 pre-restore 快照。
        </p>
        <input
          ref={restoreInput}
          type="file"
          accept=".sqlite3,.sqlite,.db,.backup"
          aria-label="选择备份文件"
          hidden
          onChange={(event) => {
            const file = event.target.files?.[0];
            if (file) void restoreBackup(file);
          }}
        />
        <div className="button-row">
          <button
            type="button"
            className="button button--primary-soft"
            onClick={() => void downloadBackup()}
            disabled={busy}
          >
            下载数据备份
          </button>
          <button
            type="button"
            className="button button--primary-soft"
            onClick={chooseRestoreFile}
            disabled={busy}
          >
            从备份恢复
          </button>
          <button
            type="button"
            className="button button--danger"
            onClick={() => void clearData()}
            disabled={busy}
          >
            清理全部数据
          </button>
          <button type="button" className="button" onClick={() => void shutdown()} disabled={busy}>
            {isDesktop ? '退出桌面应用' : '关闭本地服务'}
          </button>
        </div>
        {restoreName && busy ? <p className="form__hint">正在处理备份：{restoreName}</p> : null}
        {isDesktop ? (
          <p className="form__hint">
            {backendOwned === false
              ? '当前复用外部 cryptaloom serve；退出桌面不会停止它，请在终端另行停止。'
              : backendOwned === true
                ? '本地服务由桌面壳启动；退出桌面会停止它。窗口关闭会隐藏到托盘，不会停止服务。'
                : '退出桌面时，只有由桌面壳启动的本地服务会停止；外部服务不受影响。'}
          </p>
        ) : null}
      </section>
    </div>
  );
}
