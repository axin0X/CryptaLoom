import { useCallback, useState } from 'react';
import { api } from '../api';
import { useAsync } from '../hooks/useAsync';
import { useDialogFocus } from '../hooks/useDialogFocus';
import type { Finding } from '../types';
import { ErrorBlock, LoadingBlock } from './StateBlock';

const GUOMI_IMPACT_LABELS: Record<string, string> = {
  interface: '接口',
  certificate: '证书',
  protocol: '协议',
  key_management: '密钥管理',
  data_format: '数据格式',
};

export function AssetDrawer({
  assetId,
  onClose,
  onReview,
}: {
  readonly assetId: string;
  readonly onClose: () => void;
  readonly onReview: (assetIds: string[], status: string) => Promise<void>;
}) {
  const loader = useCallback(() => api.assets.detail(assetId), [assetId]);
  const { data, error, loading, reload } = useAsync(loader);
  const [actionError, setActionError] = useState('');
  const dialogRef = useDialogFocus(onClose);

  const review = async (status: string) => {
    setActionError('');
    try {
      await onReview([assetId], status);
      reload();
    } catch (cause) {
      setActionError(cause instanceof Error ? cause.message : '复核操作失败');
    }
  };

  return (
    <aside
      ref={dialogRef}
      className="drawer"
      role="dialog"
      aria-modal="true"
      aria-labelledby="asset-detail-title"
      tabIndex={-1}
    >
      <div className="drawer__header">
        <div>
          <p className="eyebrow">资产详情</p>
          <h2 id="asset-detail-title">{data?.asset.algorithm_id ?? '加载中'}</h2>
        </div>
        <button type="button" className="button button--small" onClick={onClose}>
          关闭
        </button>
      </div>
      {loading && !data ? <LoadingBlock /> : null}
      {error ? <ErrorBlock message={error} onRetry={reload} /> : null}
      {actionError ? <ErrorBlock message={actionError} /> : null}
      {data ? (
        <div className="drawer__body">
          <section className="detail-section" aria-labelledby="conclusion-title">
            <h3 id="conclusion-title">结论</h3>
            <dl className="facts">
              <dt>算法 / 用途</dt>
              <dd>
                <strong>{data.asset.algorithm_id}</strong> / {data.asset.usage_type} /{' '}
                {data.asset.operation}
              </dd>
              <dt>证据与状态</dt>
              <dd>
                {data.asset.confidence_level} · {data.asset.finding_status} ·{' '}
                {data.asset.review_status}
              </dd>
              <dt>参数</dt>
              <dd className="mono">{JSON.stringify(data.asset.parameters)}</dd>
              <dt>未知字段</dt>
              <dd>{data.asset.unknown_fields.join(', ') || '无'}</dd>
            </dl>
            <div className="button-row" aria-label="资产复核操作">
              <button
                type="button"
                className="button button--small"
                onClick={() => void review('accepted')}
              >
                接受
              </button>
              <button
                type="button"
                className="button button--small"
                onClick={() => void review('rejected')}
              >
                驳回
              </button>
              <button
                type="button"
                className="button button--small"
                onClick={() => void review('needs_review')}
              >
                标记待复核
              </button>
            </div>
          </section>

          <section className="detail-section" aria-labelledby="evidence-title">
            <h3 id="evidence-title">证据</h3>
            <p className="muted">共 {data.findings.length} 条跨扫描证据；只显示脱敏摘要。</p>
            {data.findings.map((finding) => (
              <EvidenceCard key={finding.finding_id} finding={finding} />
            ))}
          </section>

          <section className="detail-section" aria-labelledby="context-title">
            <h3 id="context-title">上下文</h3>
            <dl className="facts">
              <dt>源文件</dt>
              <dd>
                {data.asset.source_locations.map((location) => (
                  <div className="mono" key={`${location.path}:${location.line_start}`}>
                    {location.path}:{location.line_start}
                  </div>
                ))}
              </dd>
              <dt>密码库 / 模块</dt>
              <dd>
                {data.asset.library_id ?? '未解析'} / {data.asset.component_id ?? '未推导'}
              </dd>
              <dt>协议</dt>
              <dd>{data.asset.protocol_id ?? '未采集（运行时证据尚未实现）'}</dd>
              <dt>观察范围</dt>
              <dd>
                {data.asset.finding_count} 次命中；首次 {data.asset.first_seen_scan_id}；最近{' '}
                {data.asset.last_seen_scan_id}
              </dd>
            </dl>
          </section>

          <section className="detail-section" aria-labelledby="limits-title">
            <h3 id="limits-title">限制</h3>
            <p>{data.limitation}</p>
            <ul className="list">
              {data.asset.limitations.map((message) => (
                <li key={message}>{message}</li>
              ))}
            </ul>
          </section>

          <section className="detail-section" aria-labelledby="migration-title">
            <h3 id="migration-title">PQC 迁移评估</h3>
            <dl className="facts">
              <dt>结论 / 暴露</dt>
              <dd>
                <strong>{data.assessments.pqc.verdict}</strong> / {data.assessments.pqc.exposure}
              </dd>
              <dt>迁移状态</dt>
              <dd>
                {data.assessments.pqc.migration_status} · 当前已被攻破的断言：
                {String(data.assessments.pqc.current_compromise_asserted)}
              </dd>
              <dt>规则</dt>
              <dd className="mono">
                {data.assessments.pqc.rule.rule_id} v{data.assessments.pqc.rule.rule_version} ·
                规则包 {data.assessments.pqc.rule_pack_id} {data.assessments.pqc.rule_pack_version}
              </dd>
              <dt>上下文摘要</dt>
              <dd className="mono">
                {data.assessments.pqc.context_scope === 'provided'
                  ? '已提供上下文'
                  : '默认空上下文（不继承 PQC 页面填写值）'}{' '}
                · {data.assessments.pqc.context_digest}
              </dd>
            </dl>
            <p>理由：</p>
            <ul className="list">
              {data.assessments.pqc.rationale.map((item) => (
                <li key={item}>{item}</li>
              ))}
            </ul>
            <p>候选（不是自动替换指令）：</p>
            {data.assessments.pqc.candidates.length ? (
              data.assessments.pqc.candidates.map((candidate) => (
                <article className="evidence-card" key={candidate.algorithm_id}>
                  <h4>{candidate.algorithm_id}</h4>
                  <p className="mono">{candidate.parameter_sets.join(' / ')}</p>
                  <p>{candidate.rationale}</p>
                  {candidate.constraint_checks.map((check) => (
                    <p className="cell__warn" key={check}>
                      {check}
                    </p>
                  ))}
                </article>
              ))
            ) : (
              <p>无 PQC 替换候选；这不表示资产安全或迁移已完成。</p>
            )}
            <p>风险因素：</p>
            <ul className="list">
              {data.assessments.pqc.risk_factors.map((factor) => (
                <li key={factor.factor_id}>{factor.description}</li>
              ))}
            </ul>
            <p>未知与人工复核：</p>
            <p className="cell__warn">
              {data.assessments.pqc.unknowns.join(', ') || '无记录未知项'}
            </p>
            <ul className="list">
              {data.assessments.pqc.manual_review.map((item) => (
                <li key={item}>{item}</li>
              ))}
            </ul>
            <p>来源：</p>
            <ul className="list">
              {data.assessments.pqc.rule.references.map((reference) => (
                <li key={reference.identifier}>
                  {reference.identifier} · {reference.title} · {reference.version ?? '版本未知'}
                </li>
              ))}
            </ul>
            <p className="muted">
              PQC 评估不会自动修改源码，也不把“迁移建议”解释为已迁移或当前可被攻破。
            </p>
          </section>

          <section className="detail-section" aria-labelledby="guomi-title">
            <h3 id="guomi-title">国密适配评估</h3>
            <dl className="facts">
              <dt>结论 / 暴露</dt>
              <dd>
                <strong>{data.assessments.guomi.verdict}</strong> /{' '}
                {data.assessments.guomi.exposure}
              </dd>
              <dt>SM2 用途</dt>
              <dd>{data.assessments.guomi.sm2_role ?? '不适用'}</dd>
              <dt>合规声明</dt>
              <dd>
                compliance_claimed={String(data.assessments.guomi.compliance_claimed)} ·
                静态工程证据，不是国密合规认证
              </dd>
              <dt>规则</dt>
              <dd className="mono">
                {data.assessments.guomi.rule.rule_id} v{data.assessments.guomi.rule.rule_version} ·
                规则包 {data.assessments.guomi.rule_pack_id}{' '}
                {data.assessments.guomi.rule_pack_version}
              </dd>
              <dt>上下文摘要</dt>
              <dd className="mono">
                {data.assessments.guomi.context_scope === 'provided'
                  ? '已提供上下文'
                  : '默认空上下文（不继承页面填写值）'}{' '}
                · {data.assessments.guomi.context_digest}
              </dd>
            </dl>
            <p>候选（不是自动替换指令，也不是参数集选择）：</p>
            {data.assessments.guomi.candidates.length ? (
              data.assessments.guomi.candidates.map((candidate) => (
                <article
                  className="evidence-card"
                  key={`${candidate.algorithm_id}-${candidate.role}`}
                >
                  <h4>
                    {candidate.algorithm_id} · {candidate.role}
                  </h4>
                  <p className="mono">{candidate.parameter_sets.join(' / ')}</p>
                  <p>{candidate.rationale}</p>
                  <p>影响范围：</p>
                  <ul className="list">
                    {candidate.impacts.map((impact) => (
                      <li key={`${candidate.algorithm_id}-${impact.scope}`}>
                        <strong>{GUOMI_IMPACT_LABELS[impact.scope] ?? impact.scope}</strong>：
                        {impact.description}
                      </li>
                    ))}
                  </ul>
                  {candidate.constraint_checks.map((check) => (
                    <p className="cell__warn" key={check}>
                      {check}
                    </p>
                  ))}
                </article>
              ))
            ) : (
              <p>无国密替换候选；这不表示资产已满足国密要求或替换已完成。</p>
            )}
            <p>未知与人工复核：</p>
            <p className="cell__warn">
              {data.assessments.guomi.unknowns.join(', ') || '无记录未知项'}
            </p>
            <ul className="list">
              {data.assessments.guomi.manual_review.map((item) => (
                <li key={item}>{item}</li>
              ))}
            </ul>
            <p>规则来源：</p>
            <ul className="list">
              {data.assessments.guomi.rule.references.map((reference) => (
                <li key={reference.identifier}>
                  {reference.identifier} · {reference.title} · {reference.version ?? '版本未知'}
                </li>
              ))}
            </ul>
            <p>限制：</p>
            <ul className="list">
              {data.assessments.guomi.limitations.map((message) => (
                <li key={message}>{message}</li>
              ))}
            </ul>
          </section>
        </div>
      ) : null}
    </aside>
  );
}

function EvidenceCard({ finding }: { readonly finding: Finding }) {
  return (
    <article className="evidence-card">
      <h4>
        {finding.location.path}:{finding.location.line_start} · {finding.symbol}
      </h4>
      <p>
        {finding.confidence_level} / {finding.finding_status} / {finding.evidence_types.join(' + ')}
      </p>
      <p className="mono">
        规则包 {finding.rule_pack_id} · 规则 {finding.rule_id} v{finding.rule_version}
      </p>
      <p className="mono">摘要 {finding.excerpt_digest}</p>
      {finding.unknown_fields.length ? (
        <p className="cell__warn">未知：{finding.unknown_fields.join(', ')}</p>
      ) : null}
      {finding.limitations.map((message) => (
        <p className="muted" key={message}>
          {message}
        </p>
      ))}
    </article>
  );
}
