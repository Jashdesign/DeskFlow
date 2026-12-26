import { zodResolver } from '@hookform/resolvers/zod';
import { useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { useForm } from 'react-hook-form';
import { Link, useLocation, useNavigate, useSearchParams } from 'react-router';
import { z } from 'zod';

import { toApiError } from '@/api/errors';
import { getMembership } from '@/api/organizations';
import { useAuth } from '@/auth/context';
import { signInErrorMessage } from '@/auth/sign-in';
import { SiteLink } from '@/components/SiteLink';
import { AuthPage } from '@/components/layout/AuthPage';
import { Alert } from '@/components/ui/Alert';
import { Button } from '@/components/ui/Button';
import { PageLoader } from '@/components/ui/Feedback';
import { TextField } from '@/components/ui/Field';
import { SLUG_PATTERN, portalHref, publicHref, staffHref } from '@/config/site';
import { useSite } from '@/config/site-context';

import { membershipKey } from './context';
import { getLastWorkspace, setWorkspace } from './workspace';

const workspaceField = z
  .string()
  .trim()
  .toLowerCase()
  .min(1, 'Enter your workspace name.')
  .regex(SLUG_PATTERN, 'Use the workspace name from your registration or invitation, e.g. acme-support.');

const credentialsSchema = z.object({
  workspace: workspaceField,
  email: z.email('Enter a valid email address.'),
  password: z.string().min(1, 'Enter your password.'),
});

// Already signed in (for example after accepting an invitation): only the workspace is needed.
const workspaceSchema = z.object({ workspace: workspaceField, email: z.string(), password: z.string() });

type Values = z.infer<typeof credentialsSchema>;

interface LoginState {
  from?: string;
  notice?: string;
}

export default function StaffLoginPage() {
  const auth = useAuth();
  const site = useSite();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const location = useLocation();
  const [searchParams] = useSearchParams();
  const state = (location.state ?? {}) as LoginState;
  const signedIn = auth.status === 'signed-in';
  const [formError, setFormError] = useState<{ message: string; portalSlug?: string } | null>(null);

  const {
    register,
    handleSubmit,
    setError,
    formState: { errors, isSubmitting },
  } = useForm<Values>({
    resolver: zodResolver(signedIn ? workspaceSchema : credentialsSchema),
    defaultValues: { workspace: searchParams.get('workspace') ?? getLastWorkspace(), email: '', password: '' },
  });

  async function submit(values: Values) {
    setFormError(null);
    if (!signedIn) {
      try {
        await auth.signIn(values.email, values.password);
      } catch (error) {
        setFormError({ message: signInErrorMessage(error, { forStaff: true }) });
        return;
      }
    }
    try {
      const membership = await queryClient.fetchQuery({
        queryKey: membershipKey(values.workspace),
        queryFn: () => getMembership(values.workspace),
        staleTime: 0,
      });
      if (membership.role === 'CUSTOMER') {
        setFormError({
          message: `This account is a customer of ${membership.organization.name}, not a staff member.`,
          portalSlug: membership.organization.slug,
        });
        return;
      }
      setWorkspace(values.workspace);
      const from = state.from?.startsWith('/') ? state.from : staffHref(site, '/dashboard');
      void navigate(from, { replace: true });
    } catch (error) {
      const apiError = toApiError(error);
      if (apiError.status === 404) {
        setError('workspace', { message: "We couldn't find an active workspace with that name." });
      } else if (apiError.status === 403) {
        setError('workspace', { message: "This account isn't an active member of that workspace." });
      } else {
        setFormError({ message: apiError.message });
      }
    }
  }

  if (auth.status === 'restoring') return <PageLoader />;

  return (
    <AuthPage
      title={signedIn ? 'Choose a workspace' : 'Sign in to DeskFlow'}
      description={
        signedIn && auth.user ? (
          <>
            Signed in as <strong className="text-slate-700">{auth.user.email}</strong>.
          </>
        ) : (
          'For Company Admins and Support Agents.'
        )
      }
      footer={
        <>
          New to DeskFlow?{' '}
          <SiteLink href={publicHref(site, '/register')} className="font-medium text-brand-700 hover:underline">
            Register your company
          </SiteLink>
        </>
      }
    >
      <form onSubmit={handleSubmit(submit)} noValidate className="space-y-4">
        {auth.sessionExpired && !signedIn && <Alert tone="info">Your session has expired. Please sign in again.</Alert>}
        {state.notice && <Alert tone="warning">{state.notice}</Alert>}
        {formError && (
          <Alert tone="error">
            {formError.message}
            {formError.portalSlug && (
              <>
                {' '}
                <SiteLink
                  href={portalHref(site, formError.portalSlug, '/')}
                  className="font-medium underline"
                >
                  Go to the support portal
                </SiteLink>
              </>
            )}
          </Alert>
        )}
        <TextField
          label="Workspace"
          autoComplete="organization"
          autoCapitalize="none"
          spellCheck={false}
          hint="Your company's workspace name, from your registration or invitation."
          error={errors.workspace?.message}
          {...register('workspace')}
        />
        {!signedIn && (
          <>
            <TextField label="Email" type="email" autoComplete="email" error={errors.email?.message} {...register('email')} />
            <TextField
              label="Password"
              type="password"
              autoComplete="current-password"
              error={errors.password?.message}
              {...register('password')}
            />
          </>
        )}
        <Button type="submit" className="w-full" loading={isSubmitting}>
          {signedIn ? 'Continue' : 'Sign in'}
        </Button>
        <div className="flex flex-wrap justify-between gap-2 text-sm">
          {signedIn ? (
            <button type="button" onClick={() => void auth.signOut()} className="font-medium text-brand-700 hover:underline">
              Use a different account
            </button>
          ) : (
            <Link to="/forgot-password" state={{ back: location.pathname }} className="font-medium text-brand-700 hover:underline">
              Forgot your password?
            </Link>
          )}
        </div>
      </form>
    </AuthPage>
  );
}
