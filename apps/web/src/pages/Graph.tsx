import { useCallback, useMemo, useState } from 'react';
import { api } from '../api';
import { EmptyBlock, ErrorBlock, LoadingBlock } from '../components/StateBlock';
import { useAsync } from '../hooks/useAsync';
import { useOptionalProjectScope } from '../project-scope-context';
import type { GraphNode, GraphView } from '../types';

const KIND_LABELS: Record<string, string> = {
  project: '项目',
  module: '模块',
  source_file: '源码文件',
  package: '依赖包',
  library: '密码库',
  api: 'API',
  asset: '密码资产',
  algorithm: '算法',
  protocol: '协议（尚未采集）',
};

export function Graph() {
  const scope = useOptionalProjectScope();
  const scopedProjects = scope?.projects;
  const projectsLoader = useCallback(
    () => (scopedProjects ? Promise.resolve(scopedProjects) : api.projects.list()),
    [scopedProjects],
  );
  const { data: projects, error: projectsError } = useAsync(projectsLoader);
  const [projectId, setProjectId] = useState('');
  const [kind, setKind] = useState('');
  const [relation, setRelation] = useState('');
  const [focus, setFocus] = useState('');
  const [depth, setDepth] = useState(2);

  const effectiveProjectId =
    scope?.selectedProjectId || '' || projectId || projects?.[0]?.project_id || '';

  const graphLoader = useCallback(() => {
    if (!effectiveProjectId) return Promise.resolve(null);
    return api.projects.graph(effectiveProjectId, {
      kind: focus ? undefined : kind || undefined,
      relation: focus ? undefined : relation || undefined,
      focus: focus || undefined,
      depth: focus ? depth : undefined,
    });
  }, [depth, effectiveProjectId, focus, kind, relation]);
  const { data: graph, error, loading, reload } = useAsync(graphLoader);

  const reset = () => {
    setFocus('');
    setKind('');
    setRelation('');
  };
  const expand = (nodeId: string) => {
    setKind('');
    setRelation('');
    setFocus(nodeId);
  };
  const focusedNode = graph?.nodes.find((node) => node.node_id === graph.focus_node_id);

  return (
    <div className="page page--wide">
      <header className="page__header">
        <div className="page__heading">
          <span className="page__eyebrow">DEPENDENCY GRAPH</span>
          <h1 className="page__title">依赖关系图</h1>
          <p className="page__subtitle">
            点击节点展开局部邻域；节点详情中可直接打开对应资产证据抽屉。协议过滤已提供，但运行时协议节点尚未采集。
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

      <div className="filter-bar">
        <label>
          项目
          <select
            aria-label="图项目"
            value={effectiveProjectId}
            onChange={(event) => {
              setProjectId(event.target.value);
              scope?.selectProject(event.target.value);
              setFocus('');
            }}
          >
            <option value="">请选择</option>
            {projects?.map((project) => (
              <option value={project.project_id} key={project.project_id}>
                {project.name}
              </option>
            ))}
          </select>
        </label>
        <label>
          节点类型
          <select
            aria-label="按节点类型过滤"
            value={kind}
            disabled={Boolean(focus)}
            onChange={(event) => setKind(event.target.value)}
          >
            <option value="">全部类型</option>
            {Object.entries(KIND_LABELS).map(([value, label]) => (
              <option value={value} key={value}>
                {label}
              </option>
            ))}
          </select>
        </label>
        <label>
          关系
          <select
            aria-label="按关系过滤"
            value={relation}
            disabled={Boolean(focus)}
            onChange={(event) => setRelation(event.target.value)}
          >
            <option value="">全部关系</option>
            {[
              'contains',
              'depends_on',
              'link_hint',
              'provides_library',
              'calls_api',
              'uses_library',
              'implements_algorithm',
            ].map((value) => (
              <option value={value} key={value}>
                {value}
              </option>
            ))}
          </select>
        </label>
        <label>
          展开深度
          <select
            aria-label="邻域深度"
            value={depth}
            onChange={(event) => setDepth(Number(event.target.value))}
          >
            {[1, 2, 3, 4].map((value) => (
              <option value={value} key={value}>
                {value} 层
              </option>
            ))}
          </select>
        </label>
        {focus ? (
          <button type="button" className="button" onClick={reset}>
            返回全图
          </button>
        ) : null}
      </div>

      {projectsError ? <ErrorBlock message={projectsError} /> : null}
      {loading && !graph ? <LoadingBlock /> : null}
      {error ? <ErrorBlock message={error} onRetry={reload} /> : null}
      {!effectiveProjectId && projects?.length === 0 ? (
        <EmptyBlock>还没有项目。先添加并扫描项目，才能浏览依赖关系图。</EmptyBlock>
      ) : null}
      {graph ? <GraphBrowser graph={graph} onExpand={expand} focusedNode={focusedNode} /> : null}
    </div>
  );
}

function GraphBrowser({
  graph,
  onExpand,
  focusedNode,
}: {
  readonly graph: GraphView;
  readonly onExpand: (nodeId: string) => void;
  readonly focusedNode?: GraphNode | undefined;
}) {
  const algorithmId =
    focusedNode?.kind === 'algorithm' && typeof focusedNode.properties.algorithm_id === 'string'
      ? focusedNode.properties.algorithm_id
      : null;
  const directAssetId =
    typeof focusedNode?.properties.asset_id === 'string' ? focusedNode.properties.asset_id : null;
  const linkedAssetIds = directAssetId
    ? [directAssetId]
    : typeof focusedNode?.properties.asset_ids === 'string'
      ? focusedNode.properties.asset_ids.split(',').filter(Boolean)
      : [];
  const edgeGroups = useMemo(() => {
    const groups = new Map<
      string,
      {
        relation: string;
        source: string;
        target: string;
        count: number;
        evidence: string;
        locations: string[];
      }
    >();
    for (const edge of graph.edges) {
      const key = `${edge.relation}:${edge.source_id}:${edge.target_id}`;
      const existing = groups.get(key);
      const location = edge.path ? `${edge.path}:${edge.line_start ?? '—'}` : edge.source_uri;
      if (existing) {
        existing.count += 1;
        if (location && existing.locations.length < 3) existing.locations.push(location);
      } else {
        groups.set(key, {
          relation: edge.relation,
          source: edge.source_id,
          target: edge.target_id,
          count: 1,
          evidence: edge.evidence_type,
          locations: location ? [location] : [],
        });
      }
    }
    return [...groups.values()];
  }, [graph.edges]);
  return (
    <>
      <div className="stats-row graph-stats">
        <span>
          节点 <strong>{graph.counts.matched_nodes}</strong> / {graph.counts.nodes}
        </span>
        <span>
          边 <strong>{graph.counts.matched_edges}</strong> / {graph.counts.edges}
        </span>
        <span>截断：{graph.truncated ? '是' : '否'}</span>
        {graph.focus_node_id ? <span>局部邻域：{graph.depth} 层</span> : null}
      </div>
      {graph.nodes.length === 0 ? (
        <EmptyBlock>
          当前过滤条件下没有节点。协议节点需要 v0.8 的运行时/协议证据，本版本不会凭依赖声明虚构。
        </EmptyBlock>
      ) : (
        <GraphCanvas graph={graph} onExpand={onExpand} />
      )}
      {focusedNode ? (
        <section className="panel">
          <h2 className="panel__title">当前节点</h2>
          <dl className="facts">
            <dt>类型 / 名称</dt>
            <dd>
              {KIND_LABELS[focusedNode.kind] ?? focusedNode.kind} / {focusedNode.label}
            </dd>
            <dt>节点 ID</dt>
            <dd className="mono">{focusedNode.node_id}</dd>
            <dt>属性</dt>
            <dd className="mono">{JSON.stringify(focusedNode.properties)}</dd>
          </dl>
          {algorithmId ? (
            <a
              className="button"
              href={`#/assets?project=${encodeURIComponent(graph.project_id)}&algorithm=${encodeURIComponent(algorithmId)}`}
            >
              在资产清单中查看
            </a>
          ) : null}
          {linkedAssetIds.length ? (
            <div className="button-row" aria-label="关联资产详情">
              {linkedAssetIds.map((assetId) => (
                <a
                  className="button button--small"
                  key={assetId}
                  href={`#/assets?project=${encodeURIComponent(graph.project_id)}&asset=${encodeURIComponent(assetId)}`}
                >
                  打开资产 {assetId.slice(4, 12)}
                </a>
              ))}
            </div>
          ) : null}
        </section>
      ) : null}
      <section className="panel">
        <h2 className="panel__title">边与证据</h2>
        <p className="muted">{graph.limitation}</p>
        <div className="table-scroll">
          <table className="table table--compact">
            <thead>
              <tr>
                <th scope="col">关系</th>
                <th scope="col">源</th>
                <th scope="col">目标</th>
                <th scope="col">条数</th>
                <th scope="col">证据 / 位置</th>
              </tr>
            </thead>
            <tbody>
              {edgeGroups.map((edge) => (
                <tr key={`${edge.relation}:${edge.source}:${edge.target}`}>
                  <td>{edge.relation}</td>
                  <td className="mono">{edge.source}</td>
                  <td className="mono">{edge.target}</td>
                  <td>{edge.count}</td>
                  <td>
                    {edge.evidence}
                    <div className="muted">
                      {edge.locations.length ? edge.locations.join('；') : '—'}
                      {edge.count > edge.locations.length ? ` 等 ${edge.count} 处` : ''}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </>
  );
}

const KIND_ORDER = [
  'project',
  'module',
  'source_file',
  'package',
  'library',
  'api',
  'asset',
  'algorithm',
  'protocol',
];

function GraphCanvas({
  graph,
  onExpand,
}: {
  readonly graph: GraphView;
  readonly onExpand: (id: string) => void;
}) {
  const layout = useMemo(() => {
    const kinds = KIND_ORDER.filter((kind) => graph.nodes.some((node) => node.kind === kind));
    const positions = new Map<string, { x: number; y: number }>();
    let maxRows = 1;
    for (const [column, kind] of kinds.entries()) {
      const nodes = graph.nodes.filter((node) => node.kind === kind);
      maxRows = Math.max(maxRows, nodes.length);
      nodes.forEach((node, row) => {
        positions.set(node.node_id, { x: column * 210 + 100, y: row * 72 + 60 });
      });
    }
    return {
      positions,
      width: Math.max(760, kinds.length * 210 + 40),
      height: Math.max(360, maxRows * 72 + 100),
    };
  }, [graph.nodes]);
  const visualEdges = useMemo(() => {
    const seen = new Map<string, { edge: GraphView['edges'][number]; count: number }>();
    for (const edge of graph.edges) {
      const key = `${edge.relation}:${edge.source_id}:${edge.target_id}`;
      const existing = seen.get(key);
      if (existing) existing.count += 1;
      else seen.set(key, { edge, count: 1 });
    }
    return [...seen.values()];
  }, [graph.edges]);

  return (
    <div className="graph-canvas-scroll">
      <svg
        className="asset-graph"
        viewBox={`0 0 ${layout.width} ${layout.height}`}
        role="img"
        aria-label="密码资产依赖关系图；点击节点展开邻域"
      >
        <defs>
          <marker id="graph-arrow" markerWidth="8" markerHeight="8" refX="7" refY="3" orient="auto">
            <path d="M0,0 L0,6 L7,3 z" className="graph-arrow" />
          </marker>
        </defs>
        {visualEdges.map(({ edge, count }) => {
          const source = layout.positions.get(edge.source_id);
          const target = layout.positions.get(edge.target_id);
          if (!source || !target) return null;
          return (
            <line
              key={`${edge.relation}:${edge.source_id}:${edge.target_id}`}
              x1={source.x}
              y1={source.y}
              x2={target.x}
              y2={target.y}
              className="graph-edge"
              markerEnd="url(#graph-arrow)"
            >
              <title>
                {edge.relation}
                {count > 1 ? ` × ${count}` : ''}
              </title>
            </line>
          );
        })}
        {graph.nodes.map((node) => {
          const point = layout.positions.get(node.node_id);
          if (!point) return null;
          return (
            <g
              key={node.node_id}
              className={`graph-node graph-node--${node.kind}`}
              transform={`translate(${point.x},${point.y})`}
              role="button"
              tabIndex={0}
              aria-label={`展开节点 ${node.label}`}
              data-node-id={node.node_id}
              onClick={() => onExpand(node.node_id)}
              onKeyDown={(event) => {
                if (event.key === 'Enter' || event.key === ' ') onExpand(node.node_id);
              }}
            >
              <rect x="-82" y="-23" width="164" height="46" rx="7" />
              <text textAnchor="middle" y="-3">
                {node.label.slice(0, 22)}
              </text>
              <text textAnchor="middle" y="14" className="graph-node__kind">
                {KIND_LABELS[node.kind] ?? node.kind}
              </text>
              <title>
                {node.label} · {node.node_id}
              </title>
            </g>
          );
        })}
      </svg>
    </div>
  );
}
