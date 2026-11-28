import { useEffect, useState } from 'react';
import { api } from './api';
import { Assets } from './pages/Assets';
import { Dashboard } from './pages/Dashboard';
import { Graph } from './pages/Graph';
import { Guomi } from './pages/Guomi';
import { Migration } from './pages/Migration';
import { Pqc } from './pages/Pqc';
import { Projects } from './pages/Projects';
import { Rules } from './pages/Rules';
import { ScanHistory } from './pages/ScanHistory';
import { Settings } from './pages/Settings';
import { Validation } from './pages/Validation';
import { ProjectScopeProvider } from './project-scope';
import { useOptionalProjectScope } from './project-scope-context';

type PageKey =
  | 'dashboard'
  | 'assets'
  | 'pqc'
  | 'guomi'
  | 'migration'
  | 'validation'
  | 'graph'
  | 'projects'
  | 'scans'
  | 'rules'
  | 'settings';

type IconName =
  | 'dashboard'
  | 'assets'
  | 'pqc'
  | 'guomi'
  | 'migration'
  | 'validation'
  | 'graph'
  | 'projects'
  | 'scans'
  | 'rules'
  | 'settings'
  | 'sun'
  | 'moon';

interface Route {
  readonly key: PageKey;
  readonly label: string;
  readonly group: string;
  readonly icon: IconName;
}

const ROUTES: ReadonlyArray<Route> = [
  { key: 'dashboard', label: '总览', group: '工作台', icon: 'dashboard' },
  { key: 'projects', label: '项目', group: '工作台', icon: 'projects' },
  { key: 'scans', label: '扫描记录', group: '工作台', icon: 'scans' },
  { key: 'assets', label: '资产', group: '资产与评估', icon: 'assets' },
  { key: 'pqc', label: 'PQC 评估', group: '资产与评估', icon: 'pqc' },
  { key: 'guomi', label: '国密评估', group: '资产与评估', icon: 'guomi' },
  { key: 'migration', label: '迁移计划', group: '迁移与验证', icon: 'migration' },
  { key: 'validation', label: '迁移验证', group: '迁移与验证', icon: 'validation' },
  { key: 'graph', label: '关系图', group: '迁移与验证', icon: 'graph' },
  { key: 'rules', label: '规则', group: '系统', icon: 'rules' },
  { key: 'settings', label: '设置', group: '系统', icon: 'settings' },
];

const GROUPS = ['工作台', '资产与评估', '迁移与验证', '系统'] as const;

type Theme = 'light' | 'dark';
type OnlineState = 'checking' | 'online' | 'offline';

/**
 * Hash mutation lives outside the component: the React Compiler lint treats
 * `window.location` as an external immutable value, and an event handler that
 * only calls a plain function keeps the rule satisfied.
 */
function setHash(key: PageKey): void {
  window.location.hash = `#/${key}`;
}

function readHash(): PageKey {
  const raw = window.location.hash.replace(/^#\/?/, '').split('?')[0];
  const match = ROUTES.find((route) => route.key === raw);
  return match ? match.key : 'dashboard';
}

function readTheme(): Theme {
  const bootstrapped = document.documentElement.dataset.theme;
  if (bootstrapped === 'light' || bootstrapped === 'dark') return bootstrapped;
  try {
    const stored = window.localStorage.getItem('cryptaloom.theme');
    if (stored === 'light' || stored === 'dark') return stored;
  } catch {
    // Private browsing or a locked-down webview: fall through to the system
    // preference instead of failing to render the shell.
  }
  if (
    typeof window.matchMedia === 'function' &&
    window.matchMedia('(prefers-color-scheme: dark)').matches
  ) {
    return 'dark';
  }
  return 'light';
}

function Icon({ name }: { readonly name: IconName }) {
  const common = {
    viewBox: '0 0 24 24',
    fill: 'none',
    stroke: 'currentColor',
    strokeWidth: 1.8,
    strokeLinecap: 'round' as const,
    strokeLinejoin: 'round' as const,
    'aria-hidden': true,
    focusable: 'false' as const,
  };

  switch (name) {
    case 'dashboard':
      return (
        <svg {...common}>
          <rect x="3.5" y="3.5" width="6.5" height="6.5" rx="1.5" />
          <rect x="14" y="3.5" width="6.5" height="6.5" rx="1.5" />
          <rect x="3.5" y="14" width="6.5" height="6.5" rx="1.5" />
          <rect x="14" y="14" width="6.5" height="6.5" rx="1.5" />
        </svg>
      );
    case 'assets':
      return (
        <svg {...common}>
          <path d="M12 3.2 19 7v10l-7 4-7-4V7l7-3.8Z" />
          <path d="m5 7 7 4 7-4" />
          <path d="M12 11v10" />
        </svg>
      );
    case 'pqc':
      return (
        <svg {...common}>
          <path d="M12 3.2 19 6v6.2c0 4.1-3 7.2-7 8.8-4-1.6-7-4.7-7-8.8V6l7-2.8Z" />
          <path d="m9 12 2 2 4-5" />
        </svg>
      );
    case 'guomi':
      return (
        <svg {...common}>
          <circle cx="12" cy="12" r="8" />
          <path d="M4 12h16M12 4c2.1 2.2 3.2 5 3.2 8s-1.1 5.8-3.2 8c-2.1-2.2-3.2-5-3.2-8S9.9 6.2 12 4Z" />
        </svg>
      );
    case 'migration':
      return (
        <svg {...common}>
          <path d="M4 7h12" />
          <path d="m13 4 3 3-3 3" />
          <path d="M20 17H8" />
          <path d="m11 14-3 3 3 3" />
        </svg>
      );
    case 'validation':
      return (
        <svg {...common}>
          <circle cx="12" cy="12" r="8" />
          <path d="m8.5 12 2.4 2.4 4.8-5.2" />
        </svg>
      );
    case 'graph':
      return (
        <svg {...common}>
          <circle cx="6" cy="7" r="2.3" />
          <circle cx="18" cy="6" r="2.3" />
          <circle cx="12" cy="18" r="2.3" />
          <path d="m8.2 8.4 2.5 7.2M15.7 7.1l-2.7 8.7M8.3 6.7l7.4-.4" />
        </svg>
      );
    case 'projects':
      return (
        <svg {...common}>
          <path d="M3.5 7.2c0-.9.7-1.6 1.6-1.6h5l2 2h7.8c.9 0 1.6.7 1.6 1.6v8.6c0 .9-.7 1.6-1.6 1.6H5.1c-.9 0-1.6-.7-1.6-1.6V7.2Z" />
          <path d="M3.5 10h17" />
        </svg>
      );
    case 'scans':
      return (
        <svg {...common}>
          <circle cx="11" cy="11" r="6.3" />
          <path d="M11 7.2V11l3 2" />
          <path d="m17 17 3 3" />
        </svg>
      );
    case 'settings':
      return (
        <svg {...common}>
          <path d="M4 7h6M16 7h4M4 17h4M14 17h6" />
          <circle cx="13" cy="7" r="2.2" />
          <circle cx="11" cy="17" r="2.2" />
        </svg>
      );
    case 'rules':
      return (
        <svg {...common}>
          <path d="M6 3.5h9l4 4v13H6V3.5Z" />
          <path d="M15 3.5v4h4" />
          <path d="M9 12h7M9 15.5h5" />
          <path d="m9 8 1.5 1.5L13.5 6" />
        </svg>
      );
    case 'sun':
      return (
        <svg {...common}>
          <circle cx="12" cy="12" r="4" />
          <path d="M12 2.5v2.2M12 19.3v2.2M2.5 12h2.2M19.3 12h2.2M5.3 5.3l1.6 1.6M17.1 17.1l1.6 1.6M18.7 5.3l-1.6 1.6M6.9 17.1l-1.6 1.6" />
        </svg>
      );
    case 'moon':
      return (
        <svg {...common}>
          <path d="M19.2 14.4A8.1 8.1 0 0 1 9.6 4.8a8.1 8.1 0 1 0 9.6 9.6Z" />
        </svg>
      );
    default:
      return null;
  }
}

/**
 * Application shell.
 *
 * Routing is hash-based on purpose: the UI is served as static files by the
 * local API, so no server-side route rewriting is involved and a deep link
 * such as `#/scans` works without extra configuration.
 */
export default function App() {
  return (
    <ProjectScopeProvider>
      <AppShell />
    </ProjectScopeProvider>
  );
}

function AppShell() {
  const scope = useOptionalProjectScope();
  const [page, setPage] = useState<PageKey>(readHash);
  const [theme, setTheme] = useState<Theme>(readTheme);
  const [online, setOnline] = useState<OnlineState>('checking');
  const current = ROUTES.find((route) => route.key === page) ?? ROUTES[0]!;

  useEffect(() => {
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const check = async () => {
      try {
        const health = await api.health();
        if (!cancelled) {
          setOnline(
            health.status === 'ok' && (!health.service || health.service === 'cryptaloom')
              ? 'online'
              : 'offline',
          );
        }
      } catch {
        if (!cancelled) setOnline('offline');
      } finally {
        if (!cancelled) timer = setTimeout(() => void check(), 15_000);
      }
    };
    void check();
    return () => {
      cancelled = true;
      if (timer) clearTimeout(timer);
    };
  }, []);

  useEffect(() => {
    const onHashChange = () => setPage(readHash());
    window.addEventListener('hashchange', onHashChange);
    return () => window.removeEventListener('hashchange', onHashChange);
  }, []);

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    document.documentElement.style.colorScheme = theme;
    try {
      window.localStorage.setItem('cryptaloom.theme', theme);
    } catch {
      // Persisting the preference is a convenience, never a prerequisite.
    }
  }, [theme]);

  useEffect(() => {
    document.title = `${current.label} · CryptaLoom`;
  }, [current.label]);

  const navigate = (key: PageKey) => {
    setHash(key);
    setPage(key);
  };
  const onlineLabel =
    online === 'online'
      ? '本地服务在线'
      : online === 'offline'
        ? '本地服务离线'
        : '正在检查本地服务';

  return (
    <div className="shell">
      <aside className="sidebar">
        <div className="sidebar__brand">
          <span className="brand__mark" aria-hidden="true">
            CL
          </span>
          <div className="brand__copy">
            <strong className="brand__name">CryptaLoom</strong>
            <span className="brand__tagline">后量子密码资产工作台</span>
          </div>
        </div>

        <nav className="sidebar__nav" aria-label="主导航">
          {GROUPS.map((group) => (
            <div className="nav-group" key={group}>
              <span className="nav-group__title">{group}</span>
              {ROUTES.filter((route) => route.group === group).map((route) => (
                <button
                  key={route.key}
                  type="button"
                  className={route.key === page ? 'nav__item nav__item--active' : 'nav__item'}
                  aria-current={route.key === page ? 'page' : undefined}
                  onClick={() => navigate(route.key)}
                >
                  <span className="nav__icon">
                    <Icon name={route.icon} />
                  </span>
                  <span className="nav__label">{route.label}</span>
                </button>
              ))}
            </div>
          ))}
        </nav>

        <div className="sidebar__foot">
          <div className={`local-status local-status--${online}`} role="status" aria-live="polite">
            <span className="local-status__dot" aria-hidden="true" />
            {onlineLabel}
          </div>
          <p>源码、证据与报告只在本机流转。</p>
          <span className="stage-badge">发现 · 评估 · 迁移验证</span>
        </div>
      </aside>

      <div className="workspace">
        <header className="topbar">
          <div className="topbar__crumbs">
            <span className="topbar__group">{current.group}</span>
            <span className="topbar__slash" aria-hidden="true">
              /
            </span>
            <strong>{current.label}</strong>
          </div>
          <div className="topbar__actions">
            <label className="topbar__project">
              <span className="topbar__project-label">当前项目</span>
              <select
                aria-label="全局项目"
                value={scope?.selectedProjectId ?? ''}
                onChange={(event) => scope?.selectProject(event.target.value)}
                disabled={
                  !scope || scope.loading || scope.projects.length === 0 || page === 'dashboard'
                }
                title={
                  page === 'dashboard'
                    ? '总览汇总全部项目，不受此选择影响；进入资产、评估、迁移等页面后选择生效'
                    : scope?.error
                      ? `项目列表不可用：${scope.error}`
                      : '选择后，资产、评估、迁移、验证和关系图页面共享此项目'
                }
              >
                <option value="">全部项目 / 各页面分别选择</option>
                {scope?.projects.map((project) => (
                  <option value={project.project_id} key={project.project_id}>
                    {project.name}
                  </option>
                ))}
              </select>
            </label>
            <span className={`topbar__hint topbar__hint--${online}`} aria-live="polite">
              <span className="topbar__dot" aria-hidden="true" />
              {online === 'online'
                ? '本机服务在线 · 不上传源码'
                : online === 'offline'
                  ? '本机服务离线 · 请检查服务'
                  : '正在检查本地服务'}
            </span>
            <button
              type="button"
              className="icon-button"
              onClick={() => setTheme(theme === 'dark' ? 'light' : 'dark')}
              aria-label={theme === 'dark' ? '切换到浅色主题' : '切换到深色主题'}
              title={theme === 'dark' ? '切换到浅色主题' : '切换到深色主题'}
            >
              <Icon name={theme === 'dark' ? 'sun' : 'moon'} />
            </button>
          </div>
        </header>

        <main className="content" key={page}>
          {page === 'dashboard' ? <Dashboard onNavigate={navigate} /> : null}
          {page === 'assets' ? <Assets /> : null}
          {page === 'pqc' ? <Pqc /> : null}
          {page === 'guomi' ? <Guomi /> : null}
          {page === 'migration' ? <Migration /> : null}
          {page === 'validation' ? <Validation /> : null}
          {page === 'graph' ? <Graph /> : null}
          {page === 'projects' ? <Projects onScanStarted={() => navigate('scans')} /> : null}
          {page === 'scans' ? <ScanHistory /> : null}
          {page === 'rules' ? <Rules /> : null}
          {page === 'settings' ? <Settings theme={theme} onThemeChange={setTheme} /> : null}

          <footer className="workspace__footer">
            <span>CryptaLoom · 本地工程工具</span>
            <details className="workspace__disclaimer">
              <summary>使用边界与免责声明</summary>
              <p>
                CryptaLoom 是辅助发现与分析的工程工具，不是合规认证或渗透测试服务。
                当前版本展示跨扫描去重资产、证据、依赖关系、PQC 迁移评估、独立 Guomi
                工程评估、双目标迁移任务
                DAG、人工决策记录，以及功能测试、外部工具能力与迁移前后扫描差异组成的验证证据；
                验证任务虽由迁移计划派生，运行结果不回写任务与计划状态；
                单次测试通过不代表全系统安全，外部工具缺失会显式降级，验证状态只由运行记录更新。
              </p>
            </details>
            <span className="workspace__version">桌面端 · 本地模式</span>
          </footer>
        </main>
      </div>
    </div>
  );
}
