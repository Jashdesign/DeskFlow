import { zodResolver } from '@hookform/resolvers/zod';
import { useMutation, useQuery } from '@tanstack/react-query';
import { useState } from 'react';
import { useForm } from 'react-hook-form';
import { useParams } from 'react-router';
import { z } from 'zod';

import { errorStatus, toApiError } from '@/api/errors';
import { type NewEmployeeAccount, acceptInvitation, checkInvitation } from '@/api/organizations';
import type { InvitationAcceptance } from '@/api/types';
import { useAuth } from '@/auth/context';
import { SignInForm } from '@/auth/SignInForm';
import { SiteLink } from '@/components/SiteLink';
import { AuthPage } from '@/components/layout/AuthPage';
import { Alert } from '@/components/ui/Alert';
import { Button } from '@/components/ui/Button';
import { PageLoader } from '@/components/ui/Feedback';
import { TextField } from '@/components/ui/Field';
import { buttonStyles } from '@/components/ui/styles';
import { staffHref } from '@/config/site';
import { useSite } from '@/config/site-context';
import { applyApiErrors } from '@/lib/forms';
import { ROLE_LABELS } from '@/lib/labels';
import { setWorkspace } from '@/staff/workspace';

const ACCOUNT_EXISTS = 'An account already exists for this email address.';

const newAccountSchema = z
  .object({
    first_name: z.string().trim().min(1, 'Enter your first name.').max(150),
    last_name: z.string().trim().min(1, 'Enter your last name.').max(150),
    password: z.string().min(8, 'Use at least 8 characters.'),
    confirm_password: z.string().min(1, 'Enter the password again.'),
  })
  .refine((values) => values.password === values.confirm_password, {
    path: ['confirm_password'],
    message: 'Passwords do not match.',
  });

export default function AcceptInvitationPage() {
  const { token = '' } = useParams();
  const site = useSite();
  const auth = useAuth();
  const [mode, setMode] = useState<'new' | 'existing'>('new');
  const [notice, setNotice] = useState<string | null>(null);
  const [accepted, setAccepted] = useState<{ result: InvitationAcceptance; signedIn: boolean } | null>(null);

  // Tells the visitor straight away when the link can't be used, rather than
  // after they fill in the form. Accepting checks the link again.
  const link = useQuery({
    queryKey: ['invitation-link', token],
    queryFn: () => checkInvitation(token),
    staleTime: Infinity,
  });

  const acceptAsCurrentUser = useMutation({
    mutationFn: () => acceptInvitation(token),
    onSuccess: (result) => {
      setWorkspace(result.organization.slug);
      setAccepted({ result, signedIn: true });
    },
  });

  if (accepted) {
    const { result, signedIn } = accepted;
    const { organization } = result;
    return (
      <AuthPage
        title={`You've joined ${organization.name}`}
        description={`You're now a ${ROLE_LABELS[result.role]} in the ${organization.slug} workspace.`}
      >
        {signedIn ? (
          <SiteLink href={staffHref(site, '/dashboard')} className={buttonStyles('primary', 'md', 'w-full')}>
            Open the workspace
          </SiteLink>
        ) : (
          <SiteLink
            href={`${staffHref(site, '/login')}?workspace=${organization.slug}`}
            className={buttonStyles('primary', 'md', 'w-full')}
          >
            Sign in to {organization.name}
          </SiteLink>
        )}
      </AuthPage>
    );
  }

  if (auth.status === 'restoring' || link.isPending) return <PageLoader />;

  if (link.isError && errorStatus(link.error) === 400) {
    return (
      <AuthPage
        title="This invitation can't be used"
        description={`${link.error.message} Ask your company's admin to send you a new invitation.`}
      >
        <SiteLink href={staffHref(site, '/login')} className={buttonStyles('secondary', 'md', 'w-full')}>
          Already joined? Sign in
        </SiteLink>
      </AuthPage>
    );
  }

  if (auth.status === 'signed-in' && auth.user) {
    const error = acceptAsCurrentUser.isError ? toApiError(acceptAsCurrentUser.error) : null;
    return (
      <AuthPage
        title="Accept your invitation"
        description={
          <>
            You're signed in as <strong className="text-slate-700">{auth.user.email}</strong>. The invitation must have been sent
            to this address.
          </>
        }
      >
        <div className="space-y-4">
          {error && (
            <Alert tone="error" title="The invitation couldn't be accepted">
              {error.message}
              {error.status === 403 && ' Sign out, then sign in with the invited account or create a new one.'}
            </Alert>
          )}
          <Button className="w-full" loading={acceptAsCurrentUser.isPending} onClick={() => acceptAsCurrentUser.mutate()}>
            Accept invitation
          </Button>
          <Button variant="secondary" className="w-full" onClick={() => void auth.signOut()}>
            Use a different account
          </Button>
        </div>
      </AuthPage>
    );
  }

  if (mode === 'existing') {
    return (
      <AuthPage
        title="Sign in to accept"
        description="Sign in with the account the invitation was sent to."
        footer={
          <button type="button" onClick={() => setMode('new')} className="font-medium text-brand-700 hover:underline">
            New to DeskFlow? Create your account
          </button>
        }
      >
        <div className="space-y-4">
          {notice && <Alert tone="info">{notice}</Alert>}
          <SignInForm submitLabel="Sign in and accept" onSignedIn={() => acceptAsCurrentUser.mutate()} />
        </div>
      </AuthPage>
    );
  }

  return (
    <AuthPage
      title="Join your team on DeskFlow"
      description="Create your account to accept the invitation. Your email address is the one the invitation was sent to."
      footer={
        <button type="button" onClick={() => setMode('existing')} className="font-medium text-brand-700 hover:underline">
          Already have a DeskFlow account? Sign in to accept
        </button>
      }
    >
      <NewAccountForm
        token={token}
        onAccepted={(result) => setAccepted({ result, signedIn: false })}
        onAccountExists={(message) => {
          setNotice(message);
          setMode('existing');
        }}
      />
    </AuthPage>
  );
}

interface NewAccountFormProps {
  token: string;
  onAccepted: (result: InvitationAcceptance) => void;
  onAccountExists: (message: string) => void;
}

function NewAccountForm({ token, onAccepted, onAccountExists }: NewAccountFormProps) {
  const [formError, setFormError] = useState<string | null>(null);
  const {
    register,
    handleSubmit,
    setError,
    formState: { errors, isSubmitting },
  } = useForm<NewEmployeeAccount>({
    resolver: zodResolver(newAccountSchema),
    defaultValues: { first_name: '', last_name: '', password: '', confirm_password: '' },
  });

  async function submit(values: NewEmployeeAccount) {
    setFormError(null);
    try {
      onAccepted(await acceptInvitation(token, values));
    } catch (error) {
      const accountExists = toApiError(error).nonFieldErrors.find((message) => message.startsWith(ACCOUNT_EXISTS));
      if (accountExists) {
        onAccountExists(accountExists);
        return;
      }
      setFormError(applyApiErrors(error, setError, ['first_name', 'last_name', 'password', 'confirm_password']));
    }
  }

  return (
    <form onSubmit={handleSubmit(submit)} noValidate className="space-y-4">
      {formError && <Alert tone="error">{formError}</Alert>}
      <div className="grid gap-4 sm:grid-cols-2">
        <TextField label="First name" autoComplete="given-name" error={errors.first_name?.message} {...register('first_name')} />
        <TextField label="Last name" autoComplete="family-name" error={errors.last_name?.message} {...register('last_name')} />
      </div>
      <TextField
        label="Password"
        type="password"
        autoComplete="new-password"
        hint="At least 8 characters. Avoid common or all-number passwords."
        error={errors.password?.message}
        {...register('password')}
      />
      <TextField
        label="Confirm password"
        type="password"
        autoComplete="new-password"
        error={errors.confirm_password?.message}
        {...register('confirm_password')}
      />
      <Button type="submit" className="w-full" loading={isSubmitting}>
        Create account and join
      </Button>
    </form>
  );
}
