import type { ScanStatus } from '../types';

const LABELS: Record<ScanStatus, string> = {
  queued: '排队中',
  running: '扫描中',
  completed: '已完成',
  partial: '部分完成',
  failed: '失败',
  cancelled: '已取消',
};

/**
 * Status pill.
 *
 * `partial` is rendered differently from `completed` on purpose: the traversal
 * finished but coverage was lost, and collapsing the two would hide that.
 */
export function StatusBadge({ status }: { readonly status: ScanStatus }) {
  return (
    <span className={`badge badge--${status}`} title={status}>
      {LABELS[status]}
    </span>
  );
}
