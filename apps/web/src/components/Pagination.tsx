export function Pagination({
  offset,
  limit,
  total,
  onChange,
  label,
}: {
  readonly offset: number;
  readonly limit: number;
  readonly total: number;
  readonly onChange: (offset: number) => void;
  readonly label: string;
}) {
  const pages = Math.max(1, Math.ceil(total / limit));
  const page = Math.floor(offset / limit) + 1;
  return (
    <div className="pagination" role="group" aria-label={label}>
      <span className="pagination__summary">
        共 {total} 条 · 第 {page}/{pages} 页
      </span>
      <button
        type="button"
        className="button button--small"
        onClick={() => onChange(Math.max(0, offset - limit))}
        disabled={offset <= 0}
      >
        上一页
      </button>
      <button
        type="button"
        className="button button--small"
        onClick={() => onChange(offset + limit)}
        disabled={offset + limit >= total}
      >
        下一页
      </button>
    </div>
  );
}
