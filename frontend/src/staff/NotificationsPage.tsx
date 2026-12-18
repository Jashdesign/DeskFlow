import { PageHeader } from '@/components/layout/PageHeader';
import { NotificationCenter } from '@/components/notifications/NotificationCenter';

import { useStaff } from './context';

export default function NotificationsPage() {
  const { slug, path } = useStaff();
  return (
    <>
      <PageHeader title="Notifications" description="Ticket updates for you in this workspace." />
      <NotificationCenter
        scope={{ audience: 'staff', slug }}
        ticketHref={(ticketNumber) => path(`/tickets/${ticketNumber}`)}
      />
    </>
  );
}
