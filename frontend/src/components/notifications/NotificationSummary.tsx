import type { Notification } from '@/api/types';
import { cx } from '@/lib/cx';
import { formatDateTime, formatRelative } from '@/lib/format';

export function NotificationSummary({ notification }: { notification: Notification }) {
  const unread = !notification.is_read;
  return (
    <div className="flex gap-3">
      <span
        aria-hidden
        className={cx('mt-1.5 size-2 shrink-0 rounded-full', unread ? 'bg-brand-500' : 'bg-transparent')}
      />
      <div className="min-w-0">
        <p className={cx('text-sm text-slate-900', unread && 'font-semibold')}>
          {notification.title}
          {unread && <span className="sr-only"> (unread)</span>}
        </p>
        <p className="mt-0.5 line-clamp-2 text-sm whitespace-pre-line text-slate-600">{notification.message}</p>
        <p className="mt-1 text-xs text-slate-400">
          <time dateTime={notification.created_at} title={formatDateTime(notification.created_at)}>
            {formatRelative(notification.created_at)}
          </time>
        </p>
      </div>
    </div>
  );
}
