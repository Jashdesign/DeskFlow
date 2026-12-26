import { SiteLink } from '@/components/SiteLink';
import { Alert } from '@/components/ui/Alert';
import { buttonStyles } from '@/components/ui/styles';
import { staffHref } from '@/config/site';
import { useSite } from '@/config/site-context';

import { usePortal } from './context';

/** Staff of an organization can't use its portal as customers; the API refuses it too. */
export function StaffAccountNotice() {
  const site = useSite();
  const { slug, organization } = usePortal();
  return (
    <Alert tone="info" title={`You're signed in as a staff member of ${organization.name}`}>
      <p>Staff work on tickets in the DeskFlow staff app. This portal is for customers of {organization.name}.</p>
      <SiteLink
        href={staffHref(site, `/login?workspace=${encodeURIComponent(slug)}`)}
        className={buttonStyles('secondary', 'sm', 'mt-3')}
      >
        Open the staff app
      </SiteLink>
    </Alert>
  );
}
