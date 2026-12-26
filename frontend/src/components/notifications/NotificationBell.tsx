import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Bell } from 'lucide-react';
import { useEffect, useId, useRef, useState } from 'react';
import { Link, useNavigate } from 'react-router';

import {
  type NotificationScope,
  getUnreadCount,
  listNotifications,
  markAllNotificationsRead,
  markNotificationRead,
  notificationKeys,
} from '@/api/notifications';
import type { Notification } from '@/api/types';
import { Spinner } from '@/components/ui/Feedback';

import { NotificationSummary } from './NotificationSummary';

// Often enough to notice new work, rare enough to stay well inside the API's rate limits.
const POLL_INTERVAL_MS = 60_000;

interface NotificationBellProps {
  scope: NotificationScope;
  ticketHref: (ticketNumber: number) => string;
  allHref: string;
}

export function NotificationBell({ scope, ticketHref, allHref }: NotificationBellProps) {
  const { audience, slug } = scope;
  const keys = notificationKeys(scope);
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const [open, setOpen] = useState(false);
  const rootRef = useRef<HTMLDivElement>(null);
  const panelId = useId();

  const unread = useQuery({
    queryKey: keys.unreadCount,
    queryFn: () => getUnreadCount(scope),
    refetchInterval: POLL_INTERVAL_MS,
  });
  const recent = useQuery({ queryKey: keys.list(1), queryFn: () => listNotifications(scope, 1), enabled: open });
  const count = unread.data;

  // A changed count means new or read notifications: cached lists are stale.
  useEffect(() => {
    if (count === undefined) return;
    void queryClient.invalidateQueries({ queryKey: [...notificationKeys({ audience, slug }).all, 'list'] });
  }, [count, audience, slug, queryClient]);

  const invalidateAll = () => queryClient.invalidateQueries({ queryKey: keys.all });
  const markRead = useMutation({ mutationFn: (id: number) => markNotificationRead(scope, id), onSettled: invalidateAll });
  const markAll = useMutation({ mutationFn: () => markAllNotificationsRead(scope), onSettled: invalidateAll });

  useEffect(() => {
    if (!open) return;
    const closeOnOutsideClick = (event: MouseEvent) => {
      if (!rootRef.current?.contains(event.target as Node)) setOpen(false);
    };
    const closeOnEscape = (event: KeyboardEvent) => {
      if (event.key === 'Escape') setOpen(false);
    };
    document.addEventListener('mousedown', closeOnOutsideClick);
    document.addEventListener('keydown', closeOnEscape);
    return () => {
      document.removeEventListener('mousedown', closeOnOutsideClick);
      document.removeEventListener('keydown', closeOnEscape);
    };
  }, [open]);

  function openNotification(notification: Notification) {
    setOpen(false);
    if (!notification.is_read) markRead.mutate(notification.id);
    if (notification.ticket_number) void navigate(ticketHref(notification.ticket_number));
  }

  return (
    <div ref={rootRef} className="relative">
      <button
        type="button"
        aria-label={count ? `Notifications, ${count} unread` : 'Notifications'}
        aria-expanded={open}
        aria-controls={open ? panelId : undefined}
        onClick={() => setOpen((value) => !value)}
        className="relative rounded-lg p-2 text-slate-500 hover:bg-slate-100 hover:text-slate-700"
      >
        <Bell className="size-5" aria-hidden />
        {count ? (
          <span
            aria-hidden
            className="absolute -top-0.5 -right-0.5 min-w-5 rounded-full bg-red-500 px-1 text-center text-[11px] leading-5 font-semibold text-white"
          >
            {count > 99 ? '99+' : count}
          </span>
        ) : null}
      </button>
      {open && (
        <div
          id={panelId}
          role="region"
          aria-label="Recent notifications"
          className="absolute right-0 z-30 mt-2 w-[min(22rem,calc(100vw-2rem))] overflow-hidden rounded-xl border border-slate-200 bg-surface shadow-lg"
        >
          <div className="flex items-center justify-between border-b border-slate-100 px-4 py-3">
            <h2 className="text-sm font-semibold text-slate-900">Notifications</h2>
            <button
              type="button"
              disabled={!count || markAll.isPending}
              onClick={() => markAll.mutate()}
              className="text-xs font-medium text-brand-700 hover:underline disabled:text-slate-400 disabled:no-underline"
            >
              Mark all as read
            </button>
          </div>
          <div className="max-h-96 overflow-y-auto">
            {recent.isPending && <Spinner className="px-4 py-6" />}
            {recent.isError && <p className="px-4 py-6 text-sm text-red-700">Notifications couldn't be loaded.</p>}
            {recent.data?.results.length === 0 && (
              <p className="px-4 py-8 text-center text-sm text-slate-500">You're all caught up.</p>
            )}
            {recent.data && recent.data.results.length > 0 && (
              <ul className="divide-y divide-slate-100">
                {recent.data.results.slice(0, 6).map((notification) => (
                  <li key={notification.id}>
                    <button
                      type="button"
                      onClick={() => openNotification(notification)}
                      className="w-full px-4 py-3 text-left hover:bg-slate-50"
                    >
                      <NotificationSummary notification={notification} />
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </div>
          <Link
            to={allHref}
            onClick={() => setOpen(false)}
            className="block border-t border-slate-100 px-4 py-3 text-center text-sm font-medium text-brand-700 hover:bg-slate-50"
          >
            View all notifications
          </Link>
        </div>
      )}
    </div>
  );
}
