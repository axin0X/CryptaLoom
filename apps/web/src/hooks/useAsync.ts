import { useCallback, useEffect, useState } from 'react';

export interface AsyncState<T> {
  readonly data: T | null;
  readonly error: string | null;
  readonly loading: boolean;
}

interface Result<T> {
  readonly loader: () => Promise<T>;
  readonly attempt: number;
  readonly data: T | null;
  readonly error: string | null;
}

/**
 * Load data once, and again on demand via `reload`.
 *
 * The current request is identified by `(loader, attempt)` rather than by a
 * separate boolean. When a filter/project/page changes, the render that sees
 * the new loader immediately derives `loading: true` and hides the old payload,
 * so stale data cannot pose as the new filter's result for even one commit.
 * The effect itself only writes state from promise callbacks.
 *
 * `loader` must be stable (`useCallback`), otherwise every render would start
 * a new request.
 */
export function useAsync<T>(loader: () => Promise<T>): AsyncState<T> & { reload: () => void } {
  const [result, setResult] = useState<Result<T> | null>(null);
  const [attempt, setAttempt] = useState(0);

  const current = result !== null && result.loader === loader && result.attempt === attempt;
  const loading = !current;

  useEffect(() => {
    let cancelled = false;
    loader()
      .then((data) => {
        if (!cancelled) setResult({ loader, attempt, data, error: null });
      })
      .catch((error: unknown) => {
        if (!cancelled) {
          const message = error instanceof Error ? error.message : String(error);
          setResult({ loader, attempt, data: null, error: message });
        }
      });
    return () => {
      cancelled = true;
    };
  }, [loader, attempt]);

  const reload = useCallback(() => {
    setAttempt((value) => value + 1);
  }, []);

  return {
    data: loading ? null : result.data,
    error: loading ? null : result.error,
    loading,
    reload,
  };
}
