import { useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { useLocation, useNavigate } from 'react-router';

import { errorStatus, toApiError } from '@/api/errors';
import { getPlatformDashboard } from '@/api/platform';
import { SignInForm } from '@/auth/SignInForm';
import { useAuth } from '@/auth/context';
import { SiteLink } from '@/components/SiteLink';
import { AuthPage } from '@/components/layout/AuthPage';
import { Alert } from '@/components/ui/Alert';
import { Button } from '@/components/ui/Button';
import { PageLoader, Spinner } from '@/components/ui/Feedback';
import { staffHref } from '@/config/site';
import { useSite } from '@/config/site-context';

import { NOT_PLATFORM_ADMIN, platformKeys, usePlatformPath } from './context';

interface LoginState {
  from?: string;
  notice?: string;
}

export default function PlatformLoginPage() {
  const auth = useAuth();
  const site = useSite();
  const navigate = useNavigate();
  const location = useLocation();
  const queryClient = useQueryClient();
  const path = usePlatformPath();
  const state = (location.state ?? {}) as LoginState;
  const [checking, setChecking] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function enter(signedInHere: boolean) {
    setError(null);
    setChecking(true);
    try {
      await queryClient.fetchQuery({ queryKey: platformKeys.dashboard, queryFn: getPlatformDashboard, staleTime: 0 });
    } catch (probeError) {
      if (errorStatus(probeError) === 403) {
        // A session started here is of no use here, so it isn't kept.
        if (signedInHere) await auth.signOut();
        setError(NOT_PLATFORM_ADMIN);
      } else {
        setError(toApiError(probeError).message);
      }
      setChecking(false);
      return;
    }
    void navigate(state.from?.startsWith('/') ? state.from : path('/dashboard'), { replace: true });
  }

  if (auth.status === 'restoring') return <PageLoader />;
  const signedIn = auth.status === 'signed-in' && auth.user;

  return (
    <AuthPage
      title="Platform administration"
      description="For DeskFlow platform administrators only."
      footer={
        <>
          Company Admin or Support Agent?{' '}
          <SiteLink href={staffHref(site, '/login')} className="font-medium text-brand-700 hover:underline">
            Sign in to your workspace
          </SiteLink>
        </>
      }
    >
      {checking ? (
        <Spinner label="Checking access…" />
      ) : (
        <div className="space-y-4">
          {auth.sessionExpired && !signedIn && <Alert tone="info">Your session has expired. Please sign in again.</Alert>}
          {error && <Alert tone="error">{error}</Alert>}
          {!error && signedIn && state.notice && <Alert tone="warning">{state.notice}</Alert>}
          {signedIn ? (
            <>
              <p className="text-sm text-slate-600">
                Signed in as <strong className="text-slate-800">{signedIn.email}</strong>.
              </p>
              <Button className="w-full" onClick={() => void enter(false)}>
                Continue
              </Button>
              <button
                type="button"
                onClick={() => void auth.signOut()}
                className="text-sm font-medium text-brand-700 hover:underline"
              >
                Use a different account
              </button>
            </>
          ) : (
            <SignInForm onSignedIn={() => enter(true)} returnTo={location.pathname} />
          )}
        </div>
      )}
    </AuthPage>
  );
}
