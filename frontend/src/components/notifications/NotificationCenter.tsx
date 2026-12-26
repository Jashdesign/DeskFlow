import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { BellOff } from 'lucide-react';
import { useState } from 'react';
import { Link } from 'react-router';

import { toApiError } from '@/api/errors';
import {
  type NotificationScope,
  getUnreadCount,
  listNotifications,
  markAllNotificationsRead,
  markNotificationRead,
  notificationKeys,
} from '@/api/notifications';
import { Button } from '@/components/ui/Button';
import { Card } from '@/components/ui/Card';
import { EmptyState, PageLoader, QueryError } from '@/components/ui/Feedback';
import { Pagination } from '@/components/ui/Pagination';
import { useToast } from '@/components/ui/toast';

import { NotificationSummary } from './NotificationSummary';

interface NotificationCenterProps {
  scope: NotificationScope;
  ticketHref: (ticketNumber: number) => string;
}

export function NotificationCenter({ scope, ticketHref }: NotificationCenterProps) {
  const keys = notificationKeys(scope);
  const queryClient = useQueryClient();
  const toast = useToast();
  const [page, setPage] = useState(1);
  const list = useQuery({
    queryKey: keys.list(page),
    queryFn: () => listNotifications(scope, page),
    placeholderData: keepPreviousData,
  });
  const unread = useQuery({ queryKey: keys.unreadCount, queryFn: () => getUnreadCount(scope) });

  const onSettled = () => queryClient.invalidateQueries({ queryKey: keys.all });
  const onError = (error: unknown) => toast.error(toApiError(error).message);
  const markRead = useMutation({ mutationFn: (id: number) => markNotificationRead(scope, id), onSettled, onError });
  const markAll = useMutation({
    mutationFn: () => markAllNotificationsRead(scope),
    onSettled,
    onError,
    onSuccess: ({ updated }) => toast.success(updated === 1 ? '1 notification marked as read.' : `${updated} notifications marked as read.`),
  });

  if (list.isPending) return <PageLoader />;
  if (list.isError) return <QueryError error={list.error} onRetry={() => void list.refetch()} />;

  return (
    <Card
      title="All notifications"
      description={unread.data ? `${unread.data} unread` : 'Nothing unread'}
      actions={
        <Button variant="secondary" size="sm" disabled={!unread.data} loading={markAll.isPending} onClick={() => markAll.mutate()}>
          Mark all as read
        </Button>
      }
      bodyClassName="p-0"
    >
      {list.data.results.length === 0 ? (
        <EmptyState
          icon={BellOff}
          title="No notifications yet"
          description="You'll see new tickets, replies and status changes here."
        />
      ) : (
        <ul className="divide-y divide-slate-100">
          {list.data.results.map((notification) => (
            <li key={notification.id} className="flex items-start justify-between gap-4 px-5 py-4">
              {notification.ticket_number ? (
                <Link
                  to={ticketHref(notification.ticket_number)}
                  onClick={() => !notification.is_read && markRead.mutate(notification.id)}
                  className="min-w-0 flex-1 rounded-lg hover:opacity-80"
                >
                  <NotificationSummary notification={notification} />
                </Link>
              ) : (
                <div className="min-w-0 flex-1">
                  <NotificationSummary notification={notification} />
                </div>
              )}
              {!notification.is_read && (
                <Button variant="ghost" size="sm" onClick={() => markRead.mutate(notification.id)}>
                  Mark as read
                </Button>
              )}
            </li>
          ))}
        </ul>
      )}
      {list.data.count > 0 && (
        <div className="border-t border-slate-100 px-5 py-3">
          <Pagination page={page} count={list.data.count} onPageChange={setPage} noun={['notification', 'notifications']} />
        </div>
      )}
    </Card>
  );
}
