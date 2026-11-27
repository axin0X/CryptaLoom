import { useCallback, useState } from 'react';
import { api } from '../api';
import { ScanConfigFields } from '../components/ScanConfigFields';
import { EmptyBlock, ErrorBlock, LoadingBlock } from '../components/StateBlock';
import { getDesktopBridge } from '../desktop';
import { useAsync } from '../hooks/useAsync';
import { useDialogFocus } from '../hooks/useDialogFocus';
import { useOptionalProjectScope } from '../project-scope-context';
import type { Project, ScanConfig } from '../types';

function formatTime(value: string): string {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString();
}

export function Projects({ onScanStarted }: { readonly onScanStarted?: () => void }) {
  const scope = useOptionalProjectScope();
  const desktopBridge = getDesktopBridge();
  const canChooseDirectory = Boolean(desktopBridge?.chooseDirectory);
  const loader = useCallback(() => api.projects.list(), []);
  const { data: projects, error, loading, reload } = useAsync(loader);

  const [rootPath, setRootPath] = useState('');
  const [name, setName] = useState('');
  const [busy, setBusy] = useState(false);
  const [configProject, setConfigProject] = useState<Project | null>(null);
  const [editProject, setEditProject] = useState<Project | null>(null);
  const [message, setMessage] = useState<{ kind: 'ok' | 'error'; text: string } | null>(null);

  const refreshProjects = () => {
    reload();
    scope?.reloadProjects();
  };

  const chooseDirectory = async () => {
    if (!desktopBridge?.chooseDirectory) {
      setMessage({
        kind: 'error',
        text: '浏览器中无法打开原生目录选择器；请填写绝对路径，或使用桌面端。',
      });
      return;
    }
    try {
      const selected = await desktopBridge.chooseDirectory();
      if (selected) setRootPath(selected);
    } catch (error_) {
      setMessage({ kind: 'error', text: (error_ as Error).message });
    }
  };

  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!rootPath.trim()) {
      setMessage({ kind: 'error', text: '请填写项目目录的完整路径' });
      return;
    }
    setBusy(true);
    setMessage(null);
    try {
      const project = await api.projects.create(rootPath.trim(), name.trim() || undefined);
      setRootPath('');
      setName('');
      setMessage({ kind: 'ok', text: `已添加项目 ${project.name}` });
      refreshProjects();
      scope?.selectProject(project.project_id);
    } catch (error_) {
      setMessage({ kind: 'error', text: (error_ as Error).message });
    } finally {
      setBusy(false);
    }
  };

  const startScan = async (project: Project) => {
    setBusy(true);
    setMessage(null);
    try {
      const run = await api.scans.start(project.project_id);
      setMessage({ kind: 'ok', text: `已创建扫描任务 ${run.scan_id}，可在「扫描记录」查看进度` });
      onScanStarted?.();
    } catch (error_) {
      setMessage({ kind: 'error', text: (error_ as Error).message });
    } finally {
      setBusy(false);
    }
  };

  const remove = async (project: Project) => {
    if (!window.confirm(`删除项目「${project.name}」及其全部扫描记录？此操作不可撤销。`)) {
      return;
    }
    setBusy(true);
    try {
      await api.projects.remove(project.project_id);
      setMessage({ kind: 'ok', text: `已删除 ${project.name}` });
      if (scope?.selectedProjectId === project.project_id) scope.selectProject('');
      refreshProjects();
    } catch (error_) {
      setMessage({ kind: 'error', text: (error_ as Error).message });
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="page">
      <header className="page__header">
        <div className="page__heading">
          <span className="page__eyebrow">PROJECT REGISTRY</span>
          <h1 className="page__title">项目</h1>
          <p className="page__subtitle">
            登记被扫描的代码目录。扫描只读取其中的文件，不会执行代码，也不会写入任何文件。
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

      <form
        className="panel form project-form"
        onSubmit={(event) => {
          void submit(event);
        }}
      >
        <div className="panel__heading">
          <div>
            <h2 className="panel__title">添加项目</h2>
            <p className="panel__subtitle">
              填写本机已有目录的绝对路径。一个目录只登记一次；扫描范围由真实文件生成。
            </p>
          </div>
          <span className="panel__tag">只读扫描</span>
        </div>
        <div className="form__grid">
          <div className="form__row">
            <label className="form__label" htmlFor="root-path">
              项目目录（绝对路径）
            </label>
            <div className="input-with-action">
              <input
                id="root-path"
                className="input"
                value={rootPath}
                onChange={(event) => setRootPath(event.target.value)}
                placeholder="C:\work\my-service 或 /home/me/my-service"
                autoComplete="off"
                autoCapitalize="none"
                spellCheck={false}
                aria-describedby="root-path-hint"
              />
              <button
                type="button"
                className="button button--ghost button--small"
                onClick={() => void chooseDirectory()}
                disabled={!canChooseDirectory}
                title={
                  canChooseDirectory
                    ? '打开系统目录选择器'
                    : '仅桌面端支持原生目录选择；浏览器中请填写绝对路径'
                }
              >
                选择目录
              </button>
            </div>
            <span className="form__hint" id="root-path-hint">
              目录必须已存在；扫描不会执行源码，也不会写入文件。
              {canChooseDirectory ? ' 桌面端可直接选择目录。' : ' 浏览器中请填写绝对路径。'}
            </span>
          </div>
          <div className="form__row">
            <label className="form__label" htmlFor="project-name">
              显示名称（可选）
            </label>
            <input
              id="project-name"
              className="input"
              value={name}
              onChange={(event) => setName(event.target.value)}
              placeholder="默认使用目录名"
              autoComplete="off"
              spellCheck={false}
            />
            <span className="form__hint">仅影响界面显示，不改变扫描结果。</span>
          </div>
        </div>
        <div className="form__actions">
          <span className="form__note">添加后可立即在“扫描记录”查看进度。</span>
          <button type="submit" className="button button--primary" disabled={busy}>
            {busy ? '处理中…' : '添加项目'}
          </button>
        </div>
      </form>

      {message ? (
        <p
          className={message.kind === 'ok' ? 'flash flash--ok' : 'flash flash--error'}
          role={message.kind === 'error' ? 'alert' : 'status'}
        >
          {message.text}
        </p>
      ) : null}

      {loading && !projects ? <LoadingBlock /> : null}
      {error ? <ErrorBlock message={error} onRetry={reload} /> : null}

      {projects && projects.length === 0 ? (
        <EmptyBlock>
          <strong className="state__title">还没有项目</strong>
          <p>填写上面的目录路径并添加，系统会读取该目录的真实文件来生成扫描范围。</p>
        </EmptyBlock>
      ) : null}

      {projects && projects.length > 0 ? (
        <section className="panel panel--flush">
          {' '}
          <div className="table-toolbar">
            <div>
              <h2 className="panel__title">已登记项目</h2>
              <p className="panel__subtitle">{projects.length} 个本机代码目录</p>
            </div>
            <span className="table-toolbar__hint">扫描为只读操作</span>
          </div>
          <div className="table-scroll">
            <table className="table">
              <thead>
                <tr>
                  <th scope="col">名称</th>
                  <th scope="col">路径</th>
                  <th scope="col">添加时间</th>
                  <th scope="col">操作</th>
                </tr>
              </thead>
              <tbody>
                {projects.map((project) => (
                  <tr key={project.project_id}>
                    <td>
                      <span className="cell__strong">{project.name}</span>
                      {project.is_fixture ? (
                        <span className="badge badge--fixture">FIXTURE</span>
                      ) : null}
                      <span className="mono cell__sub">{project.project_id}</span>
                    </td>
                    <td className="mono cell__path" title={project.root_path}>
                      {project.root_path}
                    </td>
                    <td>{formatTime(project.created_at)}</td>
                    <td className="cell__actions">
                      <button
                        type="button"
                        className="button button--small button--primary-soft"
                        onClick={() => void startScan(project)}
                        disabled={busy}
                      >
                        扫描
                      </button>
                      <button
                        type="button"
                        className="button button--small"
                        onClick={() => setEditProject(project)}
                        disabled={busy}
                      >
                        编辑
                      </button>
                      <button
                        type="button"
                        className="button button--small"
                        onClick={() => setConfigProject(project)}
                        disabled={busy}
                      >
                        配置
                      </button>
                      <button
                        type="button"
                        className="button button--small button--danger-ghost"
                        onClick={() => void remove(project)}
                        disabled={busy}
                      >
                        删除
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      ) : null}

      {configProject ? (
        <ProjectConfigDialog
          project={configProject}
          onClose={() => setConfigProject(null)}
          onSaved={(updated) => {
            setConfigProject(null);
            setMessage({
              kind: 'ok',
              text: `已更新 ${updated.name} 的扫描配置；下一次扫描使用新配置。`,
            });
            refreshProjects();
          }}
        />
      ) : null}

      {editProject ? (
        <ProjectEditDialog
          project={editProject}
          canChooseDirectory={canChooseDirectory}
          onClose={() => setEditProject(null)}
          onSaved={(updated) => {
            setEditProject(null);
            setMessage({ kind: 'ok', text: `已更新项目 ${updated.name}。` });
            refreshProjects();
          }}
        />
      ) : null}
    </div>
  );
}

function ProjectEditDialog({
  project,
  canChooseDirectory,
  onClose,
  onSaved,
}: {
  readonly project: Project;
  readonly canChooseDirectory: boolean;
  readonly onClose: () => void;
  readonly onSaved: (project: Project) => void;
}) {
  const details = useAsync(
    useCallback(() => api.projects.get(project.project_id), [project.project_id]),
  );
  const scans = useAsync(
    useCallback(() => api.scans.page(project.project_id, 1, 0), [project.project_id]),
  );
  const [name, setName] = useState(project.name);
  const [rootPath, setRootPath] = useState(project.root_path);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const dialogRef = useDialogFocus(onClose);
  const latest = details.data ?? project;
  const scansKnown = scans.data !== undefined;
  const hasScans = (scans.data?.matched ?? 0) > 0;

  const chooseDirectory = async () => {
    const bridge = getDesktopBridge();
    if (!bridge?.chooseDirectory) {
      setError('浏览器中无法打开原生目录选择器；请填写绝对路径，或使用桌面端。');
      return;
    }
    try {
      const selected = await bridge.chooseDirectory();
      if (selected) setRootPath(selected);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : '选择目录失败');
    }
  };

  const save = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!name.trim()) {
      setError('项目名称不能为空。');
      return;
    }
    if (!scansKnown) {
      setError('正在读取该项目的扫描记录，请稍候再保存。');
      return;
    }
    if (!hasScans && !rootPath.trim()) {
      setError('项目目录不能为空。');
      return;
    }
    setSaving(true);
    setError('');
    try {
      const patch: { name?: string; root_path?: string } = { name: name.trim() };
      if (!hasScans && rootPath.trim() !== latest.root_path) {
        patch.root_path = rootPath.trim();
      }
      const updated = await api.projects.update(project.project_id, patch);
      onSaved(updated);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : '保存项目失败');
    } finally {
      setSaving(false);
    }
  };

  return (
    <div
      className="modal-backdrop"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) onClose();
      }}
      role="presentation"
    >
      <section
        ref={dialogRef}
        className="modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="project-edit-title"
        tabIndex={-1}
      >
        <header className="modal__header">
          <div>
            <p className="eyebrow">PROJECT IDENTITY</p>
            <h2 id="project-edit-title">项目详情</h2>
            <p className="panel__subtitle mono">{latest.project_id}</p>
          </div>
          <button type="button" className="button button--small" onClick={onClose}>
            关闭
          </button>
        </header>
        <form onSubmit={(event) => void save(event)}>
          <dl className="facts">
            <dt>添加时间</dt>
            <dd>{formatTime(latest.created_at)}</dd>
            <dt>更新时间</dt>
            <dd>{formatTime(latest.updated_at)}</dd>
            <dt>扫描记录</dt>
            <dd>
              {scansKnown ? `${scans.data?.matched ?? 0} 条` : '读取中…'}
              {!scansKnown
                ? ' · 读取完成后才能决定根路径是否可改'
                : hasScans
                  ? ' · 已有扫描，根路径不可变更'
                  : ' · 尚无扫描，可调整根路径'}
            </dd>
          </dl>
          {details.error ? (
            <p className="notice notice--warning">项目详情读取失败：{details.error}</p>
          ) : null}
          {scans.error ? (
            <p className="notice notice--warning">扫描记录读取失败：{scans.error}</p>
          ) : null}
          <div className="form__row">
            <label className="form__label" htmlFor="project-edit-name">
              显示名称
            </label>
            <input
              id="project-edit-name"
              className="input"
              value={name}
              onChange={(event) => setName(event.target.value)}
              maxLength={200}
              autoComplete="off"
              spellCheck={false}
            />
          </div>
          <div className="form__row">
            <label className="form__label" htmlFor="project-edit-root">
              项目目录（绝对路径）
            </label>
            <div className="input-with-action">
              <input
                id="project-edit-root"
                className="input"
                value={rootPath}
                onChange={(event) => setRootPath(event.target.value)}
                readOnly={!scansKnown || hasScans}
                disabled={!scansKnown || hasScans}
                autoComplete="off"
                spellCheck={false}
              />
              {scansKnown && !hasScans ? (
                <button
                  type="button"
                  className="button button--ghost button--small"
                  onClick={() => void chooseDirectory()}
                  disabled={!canChooseDirectory}
                >
                  选择目录
                </button>
              ) : null}
            </div>
            <span className="form__hint">
              {hasScans
                ? '项目已经产生扫描观测；改根路径会把旧目录的资产错误地重新归属。请新建项目，或删除旧项目后重新登记。'
                : '尚未扫描时才能修改根路径；目录必须已存在且不能被其他项目登记。'}
            </span>
          </div>
          {error ? (
            <p className="flash flash--error" role="alert">
              {error}
            </p>
          ) : null}
          <div className="form__actions">
            <span className="form__note">重命名只影响界面显示。</span>
            <button type="button" className="button" onClick={onClose} disabled={saving}>
              取消
            </button>
            <button type="submit" className="button button--primary" disabled={saving}>
              {saving ? '保存中…' : '保存项目'}
            </button>
          </div>
        </form>
      </section>
    </div>
  );
}

function ProjectConfigDialog({
  project,
  onClose,
  onSaved,
}: {
  readonly project: Project;
  readonly onClose: () => void;
  readonly onSaved: (project: Project) => void;
}) {
  const [draft, setDraft] = useState<ScanConfig>(project.scan_config);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const dialogRef = useDialogFocus(onClose);

  const save = async (event: React.FormEvent) => {
    event.preventDefault();
    setSaving(true);
    setError('');
    try {
      const updated = await api.projects.updateConfig(project.project_id, draft);
      onSaved(updated);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : '保存扫描配置失败');
    } finally {
      setSaving(false);
    }
  };

  return (
    <div
      className="modal-backdrop"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) onClose();
      }}
      role="presentation"
    >
      <section
        ref={dialogRef}
        className="modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="project-config-title"
        tabIndex={-1}
      >
        <header className="modal__header">
          <div>
            <p className="eyebrow">SCAN CONFIG</p>
            <h2 id="project-config-title">项目扫描配置</h2>
            <p className="panel__subtitle mono">{project.root_path}</p>
          </div>
          <button type="button" className="button button--small" onClick={onClose}>
            关闭
          </button>
        </header>
        <form onSubmit={(event) => void save(event)}>
          <p className="panel__note">
            配置只影响该项目下一次扫描，不会修改本机文件；全局默认值不会覆盖这里已保存的项目配置。
          </p>
          <ScanConfigFields
            config={draft}
            onChange={setDraft}
            idPrefix={`project-config-${project.project_id}`}
          />
          {error ? (
            <p className="flash flash--error" role="alert">
              {error}
            </p>
          ) : null}
          <div className="form__actions">
            <span className="form__note">保存后下次扫描生效。</span>
            <button type="button" className="button" onClick={onClose} disabled={saving}>
              取消
            </button>
            <button type="submit" className="button button--primary" disabled={saving}>
              {saving ? '保存中…' : '保存配置'}
            </button>
          </div>
        </form>
      </section>
    </div>
  );
}
