import { Link, Navigate, useLocation, useNavigate } from 'react-router';

import { useAuth } from '@/auth/context';
import { SignInForm } from '@/auth/SignInForm';
import { Alert } from '@/components/ui/Alert';
import { Card } from '@/components/ui/Card';
import { PageLoader } from '@/components/ui/Feedback';

import { usePortal } from './context';

function isState(value: unknown): value is { from?: unknown } {
  return typeof value === 'object' && value !== null;
}

export default function PortalLoginPage() {
  const auth = useAuth();
  const { organization, path } = usePortal();
  const navigate = useNavigate();
  const location = useLocation();
  const state: unknown = location.state;
  const from = isState(state) && typeof state.from === 'string' ? state.from : path('/dashboard');

  if (auth.status === 'restoring') return <PageLoader />;
  if (auth.status === 'signed-in') return <Navigate to={from} replace />;

  return (
    <div className="mx-auto max-w-md">
      <title>{`Sign in · ${organization.name} support`}</title>
      <Card>
        <h1 className="text-xl font-semibold text-slate-900">Sign in to {organization.name} support</h1>
        <p className="mt-1 mb-6 text-sm text-slate-500">Use the email address you contacted support with.</p>
        {auth.sessionExpired && (
          <Alert tone="warning" className="mb-4">
            Your session has expired. Please sign in again.
          </Alert>
        )}
        <SignInForm returnTo={location.pathname} onSignedIn={() => void navigate(from, { replace: true })} />
      </Card>
      <p className="mt-6 text-center text-sm text-slate-600">
        New here?{' '}
        <Link to={path('/tickets/new')} className="font-medium text-brand-700 hover:underline">
          Submit a request
        </Link>{' '}
        and we'll create your account when you confirm it by email.
      </p>
    </div>
  );
}
