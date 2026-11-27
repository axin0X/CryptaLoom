import { useCallback, useMemo, useState } from 'react';
import { api } from '../api';
import { EmptyBlock, ErrorBlock, LoadingBlock } from '../components/StateBlock';
import { useAsync } from '../hooks/useAsync';
import type { RuleCatalogItem, RuleValidation } from '../types';

function enabledLabel(value: boolean): string {
  return value ? '启用' : '停用';
}

export function Rules() {
  const loader = useCallback(() => api.rules.list(), []);
  const { data, error, loading, reload } = useAsync(loader);
  const [search, setSearch] = useState('');
  const [language, setLanguage] = useState('');
  const [validation, setValidation] = useState<RuleValidation | null>(null);
  const [validationError, setValidationError] = useState<string | null>(null);
  const [validating, setValidating] = useState(false);

  const languages = useMemo(
    () => [...new Set((data?.items ?? []).map((item) => item.language))].sort(),
    [data],
  );
  const filtered = useMemo(() => {
    const text = search.trim().toLowerCase();
    return (data?.items ?? []).filter((item) => {
      if (language && item.language !== language) return false;
      if (!text) return true;
      return [
        item.rule_id,
        item.rule_pack_id,
        item.algorithm,
        item.usage,
        item.operation_type,
        item.library ?? '',
        item.symbols.join(' '),
      ]
        .join(' ')
        .toLowerCase()
        .includes(text);
    });
  }, [data, language, search]);

  const validate = async () => {
    setValidating(true);
    setValidationError(null);
    setValidation(null);
    try {
      setValidation(await api.rules.validate());
    } catch (error_) {
      setValidationError(error_ instanceof Error ? error_.message : '规则校验失败');
    } finally {
      setValidating(false);
    }
  };

  return (
    <div className="page">
      <header className="page__header">
        <div className="page__heading">
          <span className="page__eyebrow">RULE PACKS</span>
          <h1 className="page__title">规则</h1>
          <p className="page__subtitle">
            当前进程加载的规则包清单、规则详情与运行时一致性校验。规则 schema、重复 id
            和最低引擎版本在启动时已经强制检查。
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
          <button
            type="button"
            className="button button--primary-soft"
            onClick={() => void validate()}
            disabled={validating}
          >
            {validating ? '校验中…' : '运行一致性校验'}
          </button>
        </div>
      </header>

      {loading && !data ? <LoadingBlock /> : null}
      {error ? <ErrorBlock message={error} onRetry={reload} /> : null}

      {data ? (
        <>
          <section className="cards" aria-label="规则统计">
            {[
              ['规则包', data.stats.packs ?? 0],
              ['规则', data.stats.rules ?? 0],
              ['启用规则', data.stats.enabled_rules ?? 0],
              ['API 检测规则', data.stats.api_detection_rules ?? 0],
              ['算法注册表', data.stats.algorithm_registry_rules ?? 0],
              ['符号', data.stats.symbols ?? 0],
            ].map(([label, value]) => (
              <div className="metric" key={String(label)}>
                <span className="metric__label">{label}</span>
                <span className="metric__value">{value}</span>
              </div>
            ))}
          </section>

          {validationError ? <ErrorBlock message={validationError} /> : null}
          {validation ? (
            <section
              className={validation.ok ? 'notice notice--info' : 'notice notice--warning'}
              aria-labelledby="rule-validation-heading"
            >
              <h2 id="rule-validation-heading" className="notice__title">
                {validation.ok ? '一致性校验通过' : '一致性校验发现问题'}
              </h2>
              <p>
                检查时间 {new Date(validation.checked_at).toLocaleString()} · 启用{' '}
                {validation.stats.enabled_rules ?? 0}/{validation.stats.rules ?? 0} 条规则 ·{' '}
                {validation.packs.length} 个规则包。
              </p>
              {validation.unresolved.algorithms.length > 0 ? (
                <p>
                  <strong>未解析算法引用：</strong>
                  {validation.unresolved.algorithms.join('；')}
                </p>
              ) : null}
              {validation.unresolved.libraries.length > 0 ? (
                <p>
                  <strong>未解析库引用：</strong>
                  {validation.unresolved.libraries.join('；')}
                </p>
              ) : null}
              {validation.ok ? <p>没有未解析的算法或库引用。</p> : null}
              <p className="muted">{validation.limitation}</p>
            </section>
          ) : null}

          <section className="panel">
            <div className="panel__header">
              <div>
                <h2 className="panel__title">规则包</h2>
                <p className="panel__note">{data.packs.length} 个已加载规则包</p>
              </div>
            </div>
            <div className="table-scroll">
              <table className="table table--compact">
                <thead>
                  <tr>
                    <th>规则包</th>
                    <th>版本</th>
                    <th>规则数</th>
                    <th>语言</th>
                    <th>说明</th>
                  </tr>
                </thead>
                <tbody>
                  {data.packs.map((pack) => (
                    <tr key={pack.rule_pack_id}>
                      <td className="mono">{pack.rule_pack_id}</td>
                      <td>{pack.rule_pack_version}</td>
                      <td>{pack.rule_count}</td>
                      <td>{pack.languages.join(', ') || '语言中立'}</td>
                      <td>{pack.description}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          <section className="panel">
            <div className="panel__header">
              <div>
                <h2 className="panel__title">规则详情</h2>
                <p className="panel__note">
                  当前筛选 {filtered.length} / {data.items.length} 条；规则只读展示。
                </p>
              </div>
            </div>
            <div className="filter-bar filter-bar--secondary">
              <label>
                搜索规则
                <input
                  aria-label="搜索规则"
                  value={search}
                  onChange={(event) => setSearch(event.target.value)}
                  placeholder="规则 ID、算法、符号或库"
                  autoComplete="off"
                  spellCheck={false}
                />
              </label>
              <label>
                语言
                <select
                  aria-label="筛选规则语言"
                  value={language}
                  onChange={(event) => setLanguage(event.target.value)}
                >
                  <option value="">全部</option>
                  {languages.map((item) => (
                    <option value={item} key={item}>
                      {item}
                    </option>
                  ))}
                </select>
              </label>
              <button
                type="button"
                className="button button--small"
                onClick={() => {
                  setSearch('');
                  setLanguage('');
                }}
              >
                清除筛选
              </button>
            </div>
            {filtered.length === 0 ? (
              <EmptyBlock>没有符合筛选条件的规则。</EmptyBlock>
            ) : (
              <div className="table-scroll">
                <table className="table table--compact">
                  <thead>
                    <tr>
                      <th>规则</th>
                      <th>语言 / 库</th>
                      <th>语义</th>
                      <th>匹配</th>
                      <th>状态</th>
                      <th>限制</th>
                    </tr>
                  </thead>
                  <tbody>
                    {filtered.map((item) => (
                      <RuleRow item={item} key={item.rule_id} />
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        </>
      ) : null}
    </div>
  );
}

function RuleRow({ item }: { readonly item: RuleCatalogItem }) {
  return (
    <tr>
      <td>
        <span className="mono">{item.rule_id}</span>
        <div className="muted mono">
          {item.rule_pack_id} · v{item.rule_version} · {item.rule_type}
        </div>
      </td>
      <td>
        {item.language}
        <div className="muted mono">{item.library ?? '—'}</div>
      </td>
      <td>
        <strong>{item.algorithm}</strong>
        <div className="muted">
          {item.usage} / {item.operation_type} / {item.api_role}
        </div>
      </td>
      <td>
        <span className="mono">{item.match_kind}</span>
        <div className="muted mono">{item.symbols.join(', ') || '—'}</div>
      </td>
      <td>
        <span className={item.enabled ? 'badge badge--completed' : 'badge badge--queued'}>
          {enabledLabel(item.enabled)}
        </span>
        <div className="muted">证据要求 {item.confidence_requirement}</div>
      </td>
      <td>
        {item.limitations.length > 0 ? (
          <details>
            <summary>展开</summary>
            <ul className="list">
              {item.limitations.map((limitation) => (
                <li key={limitation}>{limitation}</li>
              ))}
            </ul>
          </details>
        ) : (
          <span className="muted">—</span>
        )}
      </td>
    </tr>
  );
}
