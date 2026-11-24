import { useCallback, useState } from 'react';
import { api } from '../api';
import { ErrorBlock, LoadingBlock } from '../components/StateBlock';
import { StageNotice } from '../components/StageNotice';
import { useAsync } from '../hooks/useAsync';
import type { ScanConfig } from '../types';

const KB = 1024;

export function Settings({
  theme,
  onThemeChange,
}: {
  readonly theme: 'light' | 'dark';
  readonly onThemeChange: (theme: 'light' | 'dark') => void;
}) {
  const loader = useCallback(async () => {
    const [health, settings] = await Promise.all([api.health(), api.settings.get()]);
    return { health, config: settings.values.default_scan_config };
  }, []);
  const { data, error, loading, reload } = useAsync(loader);

  // The draft is only created on the first edit; until then the server value
  // is rendered directly. Keeping it derived avoids copying props into state
  // inside an effect, which React 19 flags as a cascading render.
  const [draft, setDraft] = useState<ScanConfig | null>(null);
  const [message, setMessage] = useState<{ kind: 'ok' | 'error'; text: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const [copied, setCopied] = useState(false);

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

  const clearData = async () => {
    if (
      !window.confirm('这会删除本机数据库中的全部项目、扫描记录与设置（源码文件不受影响）。继续？')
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
          <dt>平台</dt>
          <dd>{data.health.platform}</dd>
          <dt>数据目录</dt>
          <dd className="mono">{data.health.data_dir}</dd>
          <dt>数据库</dt>
          <dd className="mono">{data.health.db_path}</dd>
          <dt>schema 版本</dt>
          <dd>v{data.health.schema_version}</dd>
        </dl>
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
        <div className="form__row">
          <label className="form__label" htmlFor="excluded">
            额外排除目录（逗号分隔，按名称匹配）
          </label>
          <input
            id="excluded"
            className="input"
            value={config.excluded_dirs.join(', ')}
            onChange={(event) =>
              setDraft({
                ...config,
                excluded_dirs: event.target.value
                  .split(',')
                  .map((item) => item.trim())
                  .filter(Boolean),
              })
            }
            placeholder="third_party, vendor"
          />
        </div>
        <div className="form__grid">
          <div className="form__row">
            <label className="form__label" htmlFor="max-depth">
              最大目录深度
            </label>
            <input
              id="max-depth"
              className="input"
              type="number"
              min={1}
              value={config.max_depth}
              onChange={(event) =>
                setDraft({ ...config, max_depth: Number(event.target.value) || 1 })
              }
            />
          </div>
          <div className="form__row">
            <label className="form__label" htmlFor="max-size">
              单文件大小上限（KB）
            </label>
            <input
              id="max-size"
              className="input"
              type="number"
              min={1}
              value={Math.round(config.max_file_size_bytes / KB)}
              onChange={(event) =>
                setDraft({
                  ...config,
                  max_file_size_bytes: Math.max(1, Number(event.target.value) || 1) * KB,
                })
              }
            />
          </div>
        </div>
        <div className="checkbox-stack">
          <label className="checkbox">
            <input
              type="checkbox"
              checked={config.follow_symlinks}
              onChange={(event) => setDraft({ ...config, follow_symlinks: event.target.checked })}
            />
            <span>
              <strong>跟随符号链接</strong>
              <small>默认关闭；开启时会拒绝指向项目目录之外的链接。</small>
            </span>
          </label>
          <label className="checkbox">
            <input
              type="checkbox"
              checked={config.respect_gitignore}
              onChange={(event) => setDraft({ ...config, respect_gitignore: event.target.checked })}
            />
            <span>
              <strong>遵循项目里的 .gitignore</strong>
              <small>默认开启；关掉会连生成代码和 vendor 目录一起扫。</small>
            </span>
          </label>
        </div>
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
              清理只删除本机数据库记录，不会修改任何被扫描项目中的文件。
            </p>
          </div>
          <span className="panel__tag panel__tag--danger">不可撤销</span>
        </div>
        <div className="button-row">
          <button
            type="button"
            className="button button--danger"
            onClick={() => void clearData()}
            disabled={busy}
          >
            清理全部数据
          </button>
          <button type="button" className="button" onClick={() => void shutdown()} disabled={busy}>
            关闭本地服务
          </button>
        </div>
      </section>
    </div>
  );
}
