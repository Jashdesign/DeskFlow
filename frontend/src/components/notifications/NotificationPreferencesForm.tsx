import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';

import { toApiError } from '@/api/errors';
import {
  type NotificationScope,
  getNotificationPreferences,
  notificationKeys,
  updateNotificationPreferences,
} from '@/api/notifications';
import type { NotificationPreferences } from '@/api/types';
import { useAuth } from '@/auth/context';
import { Card } from '@/components/ui/Card';
import { PageLoader, QueryError } from '@/components/ui/Feedback';
import { Switch } from '@/components/ui/Switch';
import { useToast } from '@/components/ui/toast';

export function NotificationPreferencesForm({ scope }: { scope: NotificationScope }) {
  const keys = notificationKeys(scope);
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const toast = useToast();
  const preferences = useQuery({ queryKey: keys.preferences, queryFn: () => getNotificationPreferences(scope) });
  const update = useMutation({
    mutationFn: (changes: Partial<NotificationPreferences>) => updateNotificationPreferences(scope, changes),
    onSuccess: (saved) => {
      queryClient.setQueryData(keys.preferences, saved);
      toast.success('Notification preferences saved.');
    },
    onError: (error) => toast.error(toApiError(error).message),
  });

  if (preferences.isPending) return <PageLoader />;
  if (preferences.isError) return <QueryError error={preferences.error} onRetry={() => void preferences.refetch()} />;

  // Show the change straight away while it is being saved.
  const values = { ...preferences.data, ...(update.isPending ? update.variables : {}) };

  return (
    <Card
      title="How you're notified"
      description="The two channels are independent, and these settings only apply to this organization."
    >
      <div className="space-y-6 py-1">
        <Switch
          label="In-app notifications"
          description="Show notifications in DeskFlow, under the bell icon."
          checked={values.in_app_enabled}
          disabled={update.isPending}
          onChange={(checked) => update.mutate({ in_app_enabled: checked })}
        />
        <Switch
          label="Email notifications"
          description={user ? `Also send them by email to ${user.email}.` : 'Also send them by email.'}
          checked={values.email_enabled}
          disabled={update.isPending}
          onChange={(checked) => update.mutate({ email_enabled: checked })}
        />
      </div>
    </Card>
  );
}
