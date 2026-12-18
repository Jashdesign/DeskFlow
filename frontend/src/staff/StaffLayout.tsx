import { useQuery } from '@tanstack/react-query';
import { useMemo } from 'react';
import { Navigate, Outlet, useLocation } from 'react-router';

import { errorStatus } from '@/api/errors';
import { getMembership } from '@/api/organizations';
import { useAuth } from '@/auth/context';
import { AuthPage } from '@/components/layout/AuthPage';
import { PageLoader, QueryError } from '@/components/ui/Feedback';
import { staffHref } from '@/config/site';
import { useSite } from '@/config/site-context';

import { StaffShell } from './StaffShell';
import { StaffContext, membershipKey, useStaff } from './context';
import { getWorkspace } from './workspace';

/** Signed-in staff of the chosen workspace only; everyone else goes to the sign-in page. */
export function StaffLayout() {
  const auth = useAuth();
  const site = useSite();
  const location = useLocation();
  const workspace = getWorkspace();

  if (auth.status === 'restoring') return <PageLoader />;
  if (auth.status === 'signed-out' || !workspace) {
    return <Navigate to={staffHref(site, '/login')} replace state={{ from: location.pathname + location.search }} />;
  }
  return <StaffWorkspace slug={workspace} />;
}

function StaffWorkspace({ slug }: { slug: string }) {
  const site = useSite();
  // The membership decides what the app shows; the API enforces it on every request.
  const membership = useQuery({
    queryKey: membershipKey(slug),
    queryFn: () => getMembership(slug),
    staleTime: 5 * 60_000,
  });
  const data = membership.data;
  const context = useMemo(
    () =>
      data && {
        slug,
        membership: data,
        isAdmin: data.role === 'ADMIN',
        path: (to: string) => staffHref(site, to),
      },
    [data, slug, site],
  );

  if (membership.isPending) return <PageLoader />;
  if (membership.isError) {
    const status = errorStatus(membership.error);
    if (status === 403 || status === 404) {
      const notice =
        status === 404
          ? `The workspace "${slug}" doesn't exist or is no longer active.`
          : `This account isn't an active member of the "${slug}" workspace.`;
      return <Navigate to={staffHref(site, '/login')} replace state={{ notice }} />;
    }
    return (
      <AuthPage title="DeskFlow couldn't load your workspace">
        <QueryError error={membership.error} onRetry={() => void membership.refetch()} />
      </AuthPage>
    );
  }
  if (!context || membership.data.role === 'CUSTOMER') {
    const notice = `This account is a customer of "${slug}", not a staff member. Use the company's support portal instead.`;
    return <Navigate to={staffHref(site, '/login')} replace state={{ notice }} />;
  }

  return (
    <StaffContext value={context}>
      <StaffShell>
        <Outlet />
      </StaffShell>
    </StaffContext>
  );
}

/** Hides admin pages from agents. The API refuses their requests regardless. */
export function RequireAdmin() {
  const { isAdmin, path } = useStaff();
  return isAdmin ? <Outlet /> : <Navigate to={path('/dashboard')} replace />;
}
