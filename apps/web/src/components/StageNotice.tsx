import type { ReactNode } from 'react';

type Tone = 'warning' | 'info';

interface StageNoticeProps {
  readonly title: string;
  readonly tone?: Tone;
  readonly children: ReactNode;
}

/**
 * A presentational banner that states the product's limits explicitly.
 *
 * It keeps an empty or partial interface from being mistaken for a working
 * dashboard: what the product does *not* do is said in place.
 */
export function StageNotice({ title, tone = 'info', children }: StageNoticeProps) {
  return (
    <section className={`notice notice--${tone}`} role="status" aria-live="polite">
      <h2 className="notice__title">{title}</h2>
      <div className="notice__body">{children}</div>
    </section>
  );
}
