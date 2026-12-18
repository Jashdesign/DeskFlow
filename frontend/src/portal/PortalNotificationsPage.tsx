import { PageHeader } from '@/components/layout/PageHeader';
import { NotificationCenter } from '@/components/notifications/NotificationCenter';
import { EmptyState, PageLoader } from '@/components/ui/Feedback';

import { usePortal } from './context';

export default function PortalNotificationsPage() {
  const { slug, access, path } = usePortal();
  return (
    <>
      <PageHeader title="Notifications" description="Updates about your tickets." />
      {access === 'checking' ? (
        <PageLoader />
      ) : access === 'customer' ? (
        <NotificationCenter scope={{ audience: 'customer', slug }} ticketHref={(ticketNumber) => path(`/tickets/${ticketNumber}`)} />
      ) : (
        <EmptyState title="No notifications" description="Notifications about your tickets will appear here." />
      )}
    </>
  );
}
