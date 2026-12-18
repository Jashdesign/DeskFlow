import { PageHeader } from '@/components/layout/PageHeader';
import { NotificationPreferencesForm } from '@/components/notifications/NotificationPreferencesForm';
import { EmptyState, PageLoader } from '@/components/ui/Feedback';

import { usePortal } from './context';

export default function PortalNotificationSettingsPage() {
  const { slug, organization, access } = usePortal();
  return (
    <div className="max-w-2xl">
      <PageHeader
        title="Notification preferences"
        description={`Choose how ${organization.name} support keeps you up to date about your tickets.`}
      />
      {access === 'checking' ? (
        <PageLoader />
      ) : access === 'customer' ? (
        <NotificationPreferencesForm scope={{ audience: 'customer', slug }} />
      ) : (
        <EmptyState
          title="Nothing to set up yet"
          description="Notification preferences become available with your first ticket."
        />
      )}
    </div>
  );
}
