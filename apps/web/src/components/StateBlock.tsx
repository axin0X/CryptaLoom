import type { ReactNode } from 'react';

/**
 * Uniform rendering for the three states every page must handle:
 * loading, failure and "nothing here yet".
 *
 * PROJECT_PLAN §14 requires empty, error and degraded paths to be usable, so
 * these are shared rather than re-implemented per page with different wording.
 */
export function LoadingBlock({ label = '加载中…' }: { readonly label?: string }) {
  return (
    <div className="state state--loading" role="status" aria-live="polite">
      {label}
    </div>
  );
}

export function ErrorBlock({
  message,
  onRetry,
}: {
  readonly message: string;
  readonly onRetry?: () => void;
}) {
  return (
    <div className="state state--error" role="alert">
      <p className="state__title">请求失败</p>
      <p className="state__detail">{message}</p>
      {onRetry ? (
        <button type="button" className="button" onClick={onRetry}>
          重试
        </button>
      ) : null}
    </div>
  );
}

export function EmptyBlock({ children }: { readonly children: ReactNode }) {
  return <div className="state state--empty">{children}</div>;
}
