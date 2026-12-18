import { zodResolver } from '@hookform/resolvers/zod';
import { useMutation } from '@tanstack/react-query';
import { useForm } from 'react-hook-form';
import { useLocation } from 'react-router';
import { z } from 'zod';

import { requestPasswordReset } from '@/api/auth';
import { toApiError } from '@/api/errors';
import { SiteLink } from '@/components/SiteLink';
import { AuthPage } from '@/components/layout/AuthPage';
import { Alert } from '@/components/ui/Alert';
import { Button } from '@/components/ui/Button';
import { TextField } from '@/components/ui/Field';
import { staffHref } from '@/config/site';
import { useSite } from '@/config/site-context';

const schema = z.object({ email: z.email('Enter a valid email address.') });

export default function ForgotPasswordPage() {
  const site = useSite();
  const location = useLocation();
  const back = (location.state as { back?: string } | null)?.back ?? staffHref(site, '/login');
  const reset = useMutation({ mutationFn: (email: string) => requestPasswordReset(email) });
  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm({ resolver: zodResolver(schema), defaultValues: { email: '' } });

  return (
    <AuthPage
      title="Reset your password"
      description="Enter the email address you sign in with. If it belongs to an account, we'll email you a link to choose a new password."
      footer={
        <SiteLink href={back} className="font-medium text-brand-700 hover:underline">
          Back to sign in
        </SiteLink>
      }
    >
      {reset.isSuccess ? (
        <Alert tone="success" title="Check your email">
          {reset.data.detail} The link is valid for one hour.
        </Alert>
      ) : (
        <form onSubmit={handleSubmit(({ email }) => reset.mutate(email))} noValidate className="space-y-4">
          {reset.isError && <Alert tone="error">{toApiError(reset.error).message}</Alert>}
          <TextField label="Email" type="email" autoComplete="email" error={errors.email?.message} {...register('email')} />
          <Button type="submit" className="w-full" loading={reset.isPending}>
            Email me a reset link
          </Button>
        </form>
      )}
    </AuthPage>
  );
}
