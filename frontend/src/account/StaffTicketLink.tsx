import { useEffect } from 'react';
import { Navigate, useParams } from 'react-router';

import { useAuth } from '@/auth/context';
import { NotFound } from '@/components/layout/RootLayout';
import { PageLoader } from '@/components/ui/Feedback';
import { SLUG_PATTERN, isExternalHref, staffHref } from '@/config/site';
import { useSite } from '@/config/site-context';
import { getWorkspace } from '@/staff/workspace';

/**
 * Staff notification emails link to /organizations/<slug>/tickets/<number>/.
 * This opens the ticket in the staff app, through the sign-in page whenever
 * the workspace still has to be checked.
 */
export function StaffTicketLink() {
  const { organizationSlug = '', ticketNumber = '' } = useParams();
  const site = useSite();
  const auth = useAuth();
  const valid = SLUG_PATTERN.test(organizationSlug) && /^\d+$/.test(ticketNumber);
  const otherHost = isExternalHref(staffHref(site, '/'));
  const ticketPath = staffHref(site, `/tickets/${ticketNumber}`);

  useEffect(() => {
    if (valid && otherHost) {
      window.location.replace(staffHref(site, `/organizations/${organizationSlug}/tickets/${ticketNumber}`));
    }
  }, [valid, otherHost, site, organizationSlug, ticketNumber]);

  if (!valid) return <NotFound />;
  if (otherHost || auth.status === 'restoring') return <PageLoader />;
  if (auth.status === 'signed-in' && getWorkspace() === organizationSlug) {
    return <Navigate to={ticketPath} replace />;
  }
  return (
    <Navigate to={`${staffHref(site, '/login')}?workspace=${organizationSlug}`} replace state={{ from: ticketPath }} />
  );
}
