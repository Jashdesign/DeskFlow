import { useMutation, useQueryClient } from '@tanstack/react-query';

import { toApiError } from '@/api/errors';
import { setOrganizationActive } from '@/api/platform';
import type { PlatformOrganizationSummary } from '@/api/types';
import { ConfirmDialog } from '@/components/ui/Dialog';
import { useToast } from '@/components/ui/toast';

import { platformKeys } from './context';

/** Confirms suspending an active organization, or reactivating a suspended one. */
export function OrganizationStatusDialog({
  organization,
  onClose,
}: {
  organization: PlatformOrganizationSummary | null;
  onClose: () => void;
}) {
  const queryClient = useQueryClient();
  const toast = useToast();
  const toggle = useMutation({
    mutationFn: (target: PlatformOrganizationSummary) => setOrganizationActive(target.id, !target.is_active),
    onSuccess: (result) => {
      onClose();
      toast.success(result.detail);
      void queryClient.invalidateQueries({ queryKey: platformKeys.all });
    },
  });

  if (!organization) return null;
  const suspending = organization.is_active;
  return (
    <ConfirmDialog
      open
      title={suspending ? `Suspend ${organization.name}?` : `Reactivate ${organization.name}?`}
      description={
        suspending ? (
          <ul className="list-disc space-y-1 pl-5">
            <li>Its staff and customers lose access straight away: the staff app, portal and API answer as if it doesn’t exist.</li>
            <li>Its accounts, tickets and files are all kept.</li>
            <li>Reactivating it restores their access.</li>
          </ul>
        ) : (
          'Its staff and customers can use DeskFlow again, with all of their data as it was.'
        )
      }
      confirmLabel={suspending ? 'Suspend' : 'Reactivate'}
      danger={suspending}
      pending={toggle.isPending}
      error={toggle.isError ? toApiError(toggle.error).message : null}
      onConfirm={() => toggle.mutate(organization)}
      onClose={() => {
        toggle.reset();
        onClose();
      }}
    />
  );
}
