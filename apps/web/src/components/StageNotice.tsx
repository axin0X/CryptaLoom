import type { ReactNode } from 'react';

type Tone = 'warning' | 'info';

interface StageNoticeProps {
  readonly title: string;
  readonly tone?: Tone;
  readonly children: ReactNode;
}

/**
 * A presentational banner used to make the implementation stage explicit.
 *
 * P0 relies on this component to state what the product does *not* do yet, so
 * that an empty interface can never be mistaken for a working dashboard.
 */
export function StageNotice({ title, tone = 'info', children }: StageNoticeProps) {
  return (
    <section className={`notice notice--${tone}`} role="status" aria-live="polite">
      <h2 className="notice__title">{title}</h2>
      <div className="notice__body">{children}</div>
    </section>
  );
}
