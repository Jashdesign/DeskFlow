import { PageHeader } from '@/components/layout/PageHeader';
import { NotificationPreferencesForm } from '@/components/notifications/NotificationPreferencesForm';

import { useStaff } from './context';

export default function NotificationSettingsPage() {
  const { slug, membership } = useStaff();
  return (
    <>
      <PageHeader
        title="Notification preferences"
        description={`Choose how ${membership.organization.name} keeps you up to date about tickets.`}
      />
      <div className="max-w-2xl">
        <NotificationPreferencesForm scope={{ audience: 'staff', slug }} />
      </div>
    </>
  );
}
