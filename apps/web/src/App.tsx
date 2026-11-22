import { useEffect, useState } from 'react';
import { Assets } from './pages/Assets';
import { Dashboard } from './pages/Dashboard';
import { Graph } from './pages/Graph';
import { Guomi } from './pages/Guomi';
import { Migration } from './pages/Migration';
import { Pqc } from './pages/Pqc';
import { Projects } from './pages/Projects';
import { ScanHistory } from './pages/ScanHistory';
import { Settings } from './pages/Settings';
import { Validation } from './pages/Validation';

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
  | 'settings';

const ROUTES: ReadonlyArray<{ key: PageKey; label: string }> = [
  { key: 'dashboard', label: '总览' },
  { key: 'assets', label: '资产' },
  { key: 'pqc', label: 'PQC 评估' },
  { key: 'guomi', label: '国密评估' },
  { key: 'migration', label: '迁移计划' },
  { key: 'validation', label: '迁移验证' },
  { key: 'graph', label: '关系图' },
  { key: 'projects', label: '项目' },
  { key: 'scans', label: '扫描记录' },
  { key: 'settings', label: '设置' },
];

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

/**
 * Application shell.
 *
 * Routing is hash-based on purpose: the UI is served as static files by the
 * local API, so no server-side route rewriting is involved and a deep link
 * such as `#/scans` works without extra configuration.
 */
export default function App() {
  const [page, setPage] = useState<PageKey>(readHash);

  useEffect(() => {
    const onHashChange = () => setPage(readHash());
    window.addEventListener('hashchange', onHashChange);
    return () => window.removeEventListener('hashchange', onHashChange);
  }, []);

  const navigate = (key: PageKey) => {
    setHash(key);
    setPage(key);
  };

  return (
    <div className="shell">
      <header className="masthead">
        <div className="brand">
          <span className="brand__mark" aria-hidden="true">
            CL
          </span>
          <span className="brand__name">CryptaLoom</span>
        </div>
        <nav className="nav" aria-label="主导航">
          {ROUTES.map((route) => (
            <button
              key={route.key}
              type="button"
              className={route.key === page ? 'nav__item nav__item--active' : 'nav__item'}
              aria-current={route.key === page ? 'page' : undefined}
              onClick={() => navigate(route.key)}
            >
              {route.label}
            </button>
          ))}
        </nav>
        <span className="stage-badge">发现 · 评估 · 迁移验证</span>
      </header>

      <main className="content">
        {page === 'dashboard' ? <Dashboard /> : null}
        {page === 'assets' ? <Assets /> : null}
        {page === 'pqc' ? <Pqc /> : null}
        {page === 'guomi' ? <Guomi /> : null}
        {page === 'migration' ? <Migration /> : null}
        {page === 'validation' ? <Validation /> : null}
        {page === 'graph' ? <Graph /> : null}
        {page === 'projects' ? <Projects onScanStarted={() => navigate('scans')} /> : null}
        {page === 'scans' ? <ScanHistory /> : null}
        {page === 'settings' ? <Settings /> : null}
      </main>

      <footer className="footer">
        <p>
          CryptaLoom 是辅助发现与分析的工程工具，不是合规认证或渗透测试服务。
          当前版本展示跨扫描去重资产、证据、依赖关系、PQC 迁移评估、独立 Guomi 工程评估、
          双目标迁移任务
          DAG、人工决策记录，以及功能测试、外部工具能力与迁移前后扫描差异组成的验证证据；
          单次测试通过不代表全系统安全，外部工具缺失会显式降级，验证状态只由运行记录更新。
        </p>
      </footer>
    </div>
  );
}
