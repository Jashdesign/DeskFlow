import { cx } from '@/lib/cx';

export function Logo({ className, showName = true }: { className?: string; showName?: boolean }) {
  return (
    <span className={cx('inline-flex items-center gap-2 font-semibold text-slate-900', className)}>
      <svg viewBox="0 0 32 32" className="size-7 shrink-0" aria-hidden>
        <rect width="32" height="32" rx="8" fill="#4f46e5" />
        <path d="M9 9h7.5a7 7 0 0 1 0 14H9z" fill="none" stroke="#fff" strokeWidth="3" strokeLinejoin="round" />
        <circle cx="16.5" cy="16" r="2" fill="#fff" />
      </svg>
      {showName ? <span className="text-lg tracking-tight">DeskFlow</span> : <span className="sr-only">DeskFlow</span>}
    </span>
  );
}
