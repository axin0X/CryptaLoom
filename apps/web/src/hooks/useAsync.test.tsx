import { act, render, screen, waitFor } from '@testing-library/react';
import { useCallback, useState } from 'react';
import { beforeEach, describe, expect, it } from 'vitest';

import { useAsync } from './useAsync';

interface Deferred {
  readonly filter: string;
  resolve: (value: string) => void;
  reject: (reason: unknown) => void;
}

const pending: Deferred[] = [];

function Harness() {
  const [filter, setFilter] = useState('first');
  const loader = useCallback(
    () =>
      new Promise<string>((resolve, reject) => {
        pending.push({ filter, resolve, reject });
      }),
    [filter],
  );
  const { data, loading, error } = useAsync(loader);

  return (
    <div>
      <span data-testid="filter">{filter}</span>
      <span data-testid="data">{data ?? '无'}</span>
      <span data-testid="loading">{String(loading)}</span>
      <span data-testid="error">{error ?? '无'}</span>
      <button type="button" onClick={() => setFilter('second')}>
        切换
      </button>
    </div>
  );
}

describe('useAsync', () => {
  beforeEach(() => {
    pending.length = 0;
  });

  it('drops the previous payload and enters loading as soon as a dependency changes', async () => {
    render(<Harness />);
    await waitFor(() => expect(pending).toHaveLength(1));
    await act(async () => {
      pending[0]!.resolve('first payload');
      await Promise.resolve();
    });
    await waitFor(() => expect(screen.getByTestId('data')).toHaveTextContent('first payload'));

    act(() => {
      screen.getByRole('button', { name: '切换' }).click();
    });

    // The old payload must not keep posing as the second filter's result while
    // its request is still in flight.
    await waitFor(() => {
      expect(screen.getByTestId('filter')).toHaveTextContent('second');
      expect(screen.getByTestId('loading')).toHaveTextContent('true');
      expect(screen.getByTestId('data')).toHaveTextContent('无');
    });
    await waitFor(() => expect(pending).toHaveLength(2));

    await act(async () => {
      pending[1]!.resolve('second payload');
      await Promise.resolve();
    });
    await waitFor(() => {
      expect(screen.getByTestId('loading')).toHaveTextContent('false');
      expect(screen.getByTestId('data')).toHaveTextContent('second payload');
    });
  });

  it('surfaces a loader failure instead of keeping the previous payload', async () => {
    render(<Harness />);
    await waitFor(() => expect(pending).toHaveLength(1));
    await act(async () => {
      pending[0]!.resolve('first payload');
      await Promise.resolve();
    });
    await waitFor(() => expect(screen.getByTestId('data')).toHaveTextContent('first payload'));

    act(() => {
      screen.getByRole('button', { name: '切换' }).click();
    });
    await waitFor(() => expect(pending).toHaveLength(2));

    // A new dependency also starts a clean error state; failures surface on
    // the current filter rather than leaving the stale result visible.
    await act(async () => {
      pending[1]!.reject(new Error('second request failed'));
      await Promise.resolve();
    });
    await waitFor(() => {
      expect(screen.getByTestId('error')).toHaveTextContent('second request failed');
      expect(screen.getByTestId('data')).toHaveTextContent('无');
      expect(screen.getByTestId('loading')).toHaveTextContent('false');
    });
  });
});
