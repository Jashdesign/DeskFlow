import { AlertTriangle, CheckCircle2, Info, XCircle } from 'lucide-react';
import type { ReactNode } from 'react';

import { cx } from '@/lib/cx';

const TONES = {
  info: { icon: Info, classes: 'border-sky-200 bg-sky-50 text-sky-900', iconClass: 'text-sky-500' },
  success: { icon: CheckCircle2, classes: 'border-emerald-200 bg-emerald-50 text-emerald-900', iconClass: 'text-emerald-500' },
  warning: { icon: AlertTriangle, classes: 'border-amber-200 bg-amber-50 text-amber-900', iconClass: 'text-amber-500' },
  error: { icon: XCircle, classes: 'border-red-200 bg-red-50 text-red-900', iconClass: 'text-red-500' },
};

interface AlertProps {
  tone?: keyof typeof TONES;
  title?: string;
  children?: ReactNode;
  className?: string;
}

export function Alert({ tone = 'info', title, children, className }: AlertProps) {
  const { icon: Icon, classes, iconClass } = TONES[tone];
  return (
    <div
      role={tone === 'error' ? 'alert' : 'status'}
      className={cx('flex gap-3 rounded-lg border px-4 py-3 text-sm', classes, className)}
    >
      <Icon className={cx('mt-0.5 size-5 shrink-0', iconClass)} aria-hidden />
      <div className="min-w-0 space-y-1">
        {title && <p className="font-semibold">{title}</p>}
        {children && <div className="leading-6">{children}</div>}
      </div>
    </div>
  );
}
