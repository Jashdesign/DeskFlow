import { zodResolver } from '@hookform/resolvers/zod';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { CheckCircle2 } from 'lucide-react';
import { type ReactNode, useState } from 'react';
import { useForm } from 'react-hook-form';
import { Link, useParams } from 'react-router';
import { z } from 'zod';

import { errorStatus, toApiError } from '@/api/errors';
import { checkVisitorRequest, confirmVisitorRequest } from '@/api/portal';
import type { CustomerTicket } from '@/api/types';
import { useAuth } from '@/auth/context';
import { SignInForm } from '@/auth/SignInForm';
import { Alert } from '@/components/ui/Alert';
import { Button } from '@/components/ui/Button';
import { Card } from '@/components/ui/Card';
import { PageLoader } from '@/components/ui/Feedback';
import { TextField } from '@/components/ui/Field';
import { buttonStyles } from '@/components/ui/styles';
import { applyApiErrors } from '@/lib/forms';
import { membershipKey } from '@/staff/context';

import { portalKeys, usePortal } from './context';

const ACCOUNT_EXISTS = 'An account already exists for this email address.';

const passwordSchema = z
  .object({
    password: z.string().min(8, 'Use at least 8 characters.'),
    confirm_password: z.string().min(1, 'Enter the password again.'),
  })
  .refine((values) => values.password === values.confirm_password, {
    path: ['confirm_password'],
    message: 'Passwords do not match.',
  });
type PasswordValues = z.infer<typeof passwordSchema>;

function Panel({ title, description, children, footer }: { title: string; description?: ReactNode; children?: ReactNode; footer?: ReactNode }) {
  return (
    <div className="mx-auto max-w-md">
      <title>{`${title} · DeskFlow`}</title>
      <Card>
        <h1 className="text-xl font-semibold text-slate-900">{title}</h1>
        {description && <div className="mt-1 text-sm leading-6 text-slate-500">{description}</div>}
        {children && <div className="mt-6">{children}</div>}
      </Card>
      {footer && <div className="mt-6 text-center text-sm text-slate-600">{footer}</div>}
    </div>
  );
}

/** Opened from the emailed link: a visitor's request only becomes a ticket here. */
export default function ConfirmRequestPage() {
  const { token = '' } = useParams();
  const { slug, organization, path } = usePortal();
  const auth = useAuth();
  const queryClient = useQueryClient();
  const [mode, setMode] = useState<'new' | 'existing'>('new');
  const [notice, setNotice] = useState<string | null>(null);
  const [confirmed, setConfirmed] = useState<{ ticket: CustomerTicket; signedIn: boolean } | null>(null);

  // Tells the visitor straight away when the link can't be used, rather than
  // after they choose a password. Confirming checks the link again.
  const link = useQuery({
    queryKey: ['visitor-request-link', slug, token],
    queryFn: () => checkVisitorRequest(slug, token),
    staleTime: Infinity,
  });

  const confirmAsCurrentUser = useMutation({
    mutationFn: () => confirmVisitorRequest(slug, token),
    onSuccess: (ticket) => {
      // The account may have just become a customer of this organization.
      void queryClient.invalidateQueries({ queryKey: membershipKey(slug) });
      void queryClient.invalidateQueries({ queryKey: portalKeys.tickets(slug) });
      setConfirmed({ ticket, signedIn: true });
    },
  });

  if (confirmed) {
    const { ticket, signedIn } = confirmed;
    const ticketPath = path(`/tickets/${ticket.number}`);
    return (
      <Panel
        title="Your request was sent"
        description={`Ticket #${ticket.number} "${ticket.subject}" is now with the ${organization.name} support team. You'll be notified when they reply.`}
      >
        <div className="flex flex-col items-center gap-4">
          <CheckCircle2 className="size-10 text-emerald-500" aria-hidden />
          {signedIn ? (
            <Link to={ticketPath} className={buttonStyles('primary', 'md', 'w-full')}>
              View your ticket
            </Link>
          ) : (
            <Link to={path('/login')} state={{ from: ticketPath }} className={buttonStyles('primary', 'md', 'w-full')}>
              Sign in to follow your ticket
            </Link>
          )}
        </div>
      </Panel>
    );
  }

  if (auth.status === 'restoring' || link.isPending) return <PageLoader />;

  if (link.isError && errorStatus(link.error) === 400) {
    return (
      <Panel title="This link can't be used" description={link.error.message}>
        <div className="flex flex-col gap-3">
          <Link to={path('/tickets/new')} className={buttonStyles('primary', 'md', 'w-full')}>
            Send a new request
          </Link>
          <Link to={path('/login')} className={buttonStyles('secondary', 'md', 'w-full')}>
            Sign in to see your tickets
          </Link>
        </div>
      </Panel>
    );
  }

  if (auth.status === 'signed-in' && auth.user) {
    const error = confirmAsCurrentUser.isError ? toApiError(confirmAsCurrentUser.error) : null;
    return (
      <Panel
        title="Confirm your request"
        description={
          <>
            You're signed in as <strong className="text-slate-700">{auth.user.email}</strong>. The request must have been
            made with this address.
          </>
        }
      >
        <div className="space-y-4">
          {error && (
            <Alert tone="error" title="The request couldn't be confirmed">
              {error.message}
              {error.status === 403 && ' Sign out, then sign in with the account for the address you used.'}
            </Alert>
          )}
          <Button className="w-full" loading={confirmAsCurrentUser.isPending} onClick={() => confirmAsCurrentUser.mutate()}>
            Confirm my request
          </Button>
          <Button variant="secondary" className="w-full" onClick={() => void auth.signOut()}>
            Use a different account
          </Button>
        </div>
      </Panel>
    );
  }

  if (mode === 'existing') {
    return (
      <Panel
        title="Sign in to confirm"
        description="Sign in with the account for the email address you used in your request."
        footer={
          <button type="button" onClick={() => setMode('new')} className="font-medium text-brand-700 hover:underline">
            No account yet? Set a password instead
          </button>
        }
      >
        <div className="space-y-4">
          {notice && <Alert tone="info">{notice}</Alert>}
          <SignInForm submitLabel="Sign in and confirm" onSignedIn={() => confirmAsCurrentUser.mutate()} />
        </div>
      </Panel>
    );
  }

  return (
    <Panel
      title="Confirm your request"
      description={`Choose a password for your ${organization.name} support account. Your email address is the one you used in the request.`}
      footer={
        <button type="button" onClick={() => setMode('existing')} className="font-medium text-brand-700 hover:underline">
          Already have an account? Sign in to confirm
        </button>
      }
    >
      <NewAccountForm
        onConfirmed={(ticket) => setConfirmed({ ticket, signedIn: false })}
        onAccountExists={(message) => {
          setNotice(message);
          setMode('existing');
        }}
      />
    </Panel>
  );
}

interface NewAccountFormProps {
  onConfirmed: (ticket: CustomerTicket) => void;
  onAccountExists: (message: string) => void;
}

function NewAccountForm({ onConfirmed, onAccountExists }: NewAccountFormProps) {
  const { token = '' } = useParams();
  const { slug } = usePortal();
  const [formError, setFormError] = useState<string | null>(null);
  const {
    register,
    handleSubmit,
    setError,
    formState: { errors, isSubmitting },
  } = useForm<PasswordValues>({
    resolver: zodResolver(passwordSchema),
    defaultValues: { password: '', confirm_password: '' },
  });

  async function submit(values: PasswordValues) {
    setFormError(null);
    try {
      onConfirmed(await confirmVisitorRequest(slug, token, values));
    } catch (error) {
      // Never a second account for the same email: the existing one signs in instead.
      const accountExists = toApiError(error).nonFieldErrors.find((message) => message.startsWith(ACCOUNT_EXISTS));
      if (accountExists) {
        onAccountExists(accountExists);
        return;
      }
      setFormError(applyApiErrors(error, setError, ['password', 'confirm_password']));
    }
  }

  return (
    <form onSubmit={handleSubmit(submit)} noValidate className="space-y-4">
      {formError && <Alert tone="error">{formError}</Alert>}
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
        Create account and confirm
      </Button>
    </form>
  );
}
