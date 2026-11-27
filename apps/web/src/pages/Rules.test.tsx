import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { Rules } from './Rules';
import type { RuleCatalog, RuleValidation } from '../types';

const requestUrl = (input: RequestInfo | URL) =>
  typeof input === 'string' ? input : input instanceof URL ? input.href : input.url;

const CATALOG: RuleCatalog = {
  stats: {
    packs: 2,
    rules: 2,
    enabled_rules: 2,
    api_detection_rules: 2,
    algorithm_registry_rules: 0,
    library_rules: 0,
    symbols: 3,
  },
  packs: [
    {
      rule_pack_id: 'builtin.python',
      rule_pack_version: 1,
      description: 'Python 常见密码 API',
      rule_count: 1,
      languages: ['python'],
    },
    {
      rule_pack_id: 'builtin.c',
      rule_pack_version: 1,
      description: 'C 常见密码 API',
      rule_count: 1,
      languages: ['c'],
    },
  ],
  items: [
    {
      rule_id: 'crypto.api.python.cryptography.rsa_sign',
      rule_pack_id: 'builtin.python',
      rule_version: 1,
      rule_type: 'api_detection',
      language: 'python',
      library: 'cryptography',
      symbols: ['cryptography.hazmat.primitives.asymmetric.rsa'],
      match_kind: 'symbol',
      algorithm: 'rsa',
      usage: 'digital_signature',
      operation_type: 'sign',
      api_role: 'sign',
      confidence_requirement: 'C3',
      limitations: ['静态分析不证明运行时执行'],
      enabled: true,
    },
    {
      rule_id: 'crypto.api.c.gmssl.sm2_encrypt',
      rule_pack_id: 'builtin.c',
      rule_version: 1,
      rule_type: 'api_detection',
      language: 'c',
      library: 'gmssl',
      symbols: ['sm2_encrypt'],
      match_kind: 'symbol',
      algorithm: 'sm2',
      usage: 'data_encryption',
      operation_type: 'encrypt',
      api_role: 'encrypt',
      confidence_requirement: 'C2',
      limitations: [],
      enabled: true,
    },
  ],
};

const VALIDATION: RuleValidation = {
  ok: true,
  checked_at: '2026-11-27T10:00:00+00:00',
  stats: CATALOG.stats,
  unresolved: { algorithms: [], libraries: [] },
  packs: CATALOG.packs.map((pack) => ({
    rule_pack_id: pack.rule_pack_id,
    rule_pack_version: pack.rule_pack_version,
    rule_count: pack.rule_count,
  })),
  limitation: '只校验当前进程已加载的规则注册表；外部规则包不会自动重新加载。',
};

function response(payload: unknown): Response {
  return {
    ok: true,
    status: 200,
    statusText: 'OK',
    json: () => Promise.resolve(payload),
  } as Response;
}

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe('Rules', () => {
  it('lists loaded packs, filters rule details and shows consistency results', async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = requestUrl(input);
      if (url.endsWith('/api/rules/validate') && init?.method === 'POST') {
        return response(VALIDATION);
      }
      if (url.endsWith('/api/rules')) return response(CATALOG);
      return Promise.reject(new Error(`unexpected request: ${url}`));
    });
    vi.stubGlobal('fetch', fetchMock);

    render(<Rules />);

    expect(await screen.findByText('builtin.c')).toBeInTheDocument();
    expect(screen.getAllByText('builtin.python').length).toBeGreaterThan(0);
    expect(screen.getByText(/当前筛选 2 \/ 2 条/)).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText('搜索规则'), { target: { value: 'gmssl' } });
    await waitFor(() => expect(screen.getByText(/当前筛选 1 \/ 2 条/)).toBeInTheDocument());
    expect(screen.queryByText('crypto.api.python.cryptography.rsa_sign')).not.toBeInTheDocument();

    fireEvent.change(screen.getByLabelText('筛选规则语言'), { target: { value: 'c' } });
    expect(screen.getByText('crypto.api.c.gmssl.sm2_encrypt')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: '运行一致性校验' }));
    expect(await screen.findByText('一致性校验通过')).toBeInTheDocument();
    expect(screen.getByText(/启用 2\/2 条规则/)).toBeInTheDocument();
    expect(screen.getByText(/没有未解析的算法或库引用/)).toBeInTheDocument();
  });

  it('surfaces unresolved references instead of claiming a clean registry', async () => {
    const broken: RuleValidation = {
      ...VALIDATION,
      ok: false,
      unresolved: { algorithms: ['sm9'], libraries: ['weird-crypto'] },
    };
    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = requestUrl(input);
        if (url.endsWith('/api/rules/validate') && init?.method === 'POST') {
          return response(broken);
        }
        if (url.endsWith('/api/rules')) return response(CATALOG);
        return Promise.reject(new Error(`unexpected request: ${url}`));
      }),
    );

    render(<Rules />);
    fireEvent.click(await screen.findByRole('button', { name: '运行一致性校验' }));

    expect(await screen.findByText('一致性校验发现问题')).toBeInTheDocument();
    expect(screen.getByText(/未解析算法引用/)).toBeInTheDocument();
    expect(screen.getByText(/sm9/)).toBeInTheDocument();
    expect(screen.getByText(/未解析库引用/)).toBeInTheDocument();
    expect(screen.getByText(/weird-crypto/)).toBeInTheDocument();
  });
});
