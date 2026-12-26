import { useQuery } from '@tanstack/react-query';
import { Navigate, Outlet, useLocation } from 'react-router';

import { errorStatus } from '@/api/errors';
import { getPlatformDashboard } from '@/api/platform';
import { useAuth } from '@/auth/context';
import { AuthPage } from '@/components/layout/AuthPage';
import { PageLoader, QueryError } from '@/components/ui/Feedback';

import { PlatformShell } from './PlatformShell';
import { NOT_PLATFORM_ADMIN, platformKeys, usePlatformPath } from './context';

/** Signed-in Platform Admins only. The API refuses everyone else on every request. */
export function PlatformLayout() {
  const auth = useAuth();
  const path = usePlatformPath();
  const location = useLocation();

  if (auth.status === 'restoring') return <PageLoader />;
  if (auth.status === 'signed-out') {
    return <Navigate to={path('/login')} replace state={{ from: location.pathname + location.search }} />;
  }
  return <PlatformAccess />;
}

function PlatformAccess() {
  const path = usePlatformPath();
  // Only Platform Admins can read the dashboard, so it doubles as the access check.
  const dashboard = useQuery({ queryKey: platformKeys.dashboard, queryFn: getPlatformDashboard });

  if (dashboard.isPending) return <PageLoader />;
  if (dashboard.isError && errorStatus(dashboard.error) === 403) {
    return <Navigate to={path('/login')} replace state={{ notice: NOT_PLATFORM_ADMIN }} />;
  }
  if (dashboard.isError && !dashboard.data) {
    return (
      <AuthPage title="DeskFlow couldn't load platform administration">
        <QueryError error={dashboard.error} onRetry={() => void dashboard.refetch()} />
      </AuthPage>
    );
  }
  return (
    <PlatformShell>
      <Outlet />
    </PlatformShell>
  );
}
