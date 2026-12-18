import { zodResolver } from '@hookform/resolvers/zod';
import { useState } from 'react';
import { useForm } from 'react-hook-form';
import { Link, useParams } from 'react-router';
import { z } from 'zod';

import { confirmPasswordReset } from '@/api/auth';
import { SiteLink } from '@/components/SiteLink';
import { AuthPage } from '@/components/layout/AuthPage';
import { Alert } from '@/components/ui/Alert';
import { Button } from '@/components/ui/Button';
import { TextField } from '@/components/ui/Field';
import { buttonStyles } from '@/components/ui/styles';
import { staffHref } from '@/config/site';
import { useSite } from '@/config/site-context';
import { applyApiErrors } from '@/lib/forms';

// The API has no confirmation field, so the match is checked here.
const schema = z
  .object({
    new_password: z.string().min(8, 'Use at least 8 characters.'),
    confirm_password: z.string().min(1, 'Enter the new password again.'),
  })
  .refine((values) => values.new_password === values.confirm_password, {
    path: ['confirm_password'],
    message: 'Passwords do not match.',
  });

type Values = z.infer<typeof schema>;

export default function ResetPasswordPage() {
  const { uid = '', token = '' } = useParams();
  const site = useSite();
  const [done, setDone] = useState<string | null>(null);
  const [formError, setFormError] = useState<string | null>(null);
  const {
    register,
    handleSubmit,
    setError,
    formState: { errors, isSubmitting },
  } = useForm<Values>({ resolver: zodResolver(schema), defaultValues: { new_password: '', confirm_password: '' } });

  async function submit(values: Values) {
    setFormError(null);
    try {
      const result = await confirmPasswordReset({ uid, token, new_password: values.new_password });
      setDone(result.detail);
    } catch (error) {
      setFormError(applyApiErrors(error, setError, ['new_password']));
    }
  }

  if (done) {
    return (
      <AuthPage title="Password changed" description={done}>
        <div className="space-y-3">
          <SiteLink href={staffHref(site, '/login')} className={buttonStyles('primary', 'md', 'w-full')}>
            Sign in to the staff app
          </SiteLink>
          <p className="text-center text-sm text-slate-500">Customers can sign in from their company's support portal.</p>
        </div>
      </AuthPage>
    );
  }

  return (
    <AuthPage title="Choose a new password" description="Use at least 8 characters. Avoid common or all-number passwords.">
      <form onSubmit={handleSubmit(submit)} noValidate className="space-y-4">
        {formError && (
          <Alert tone="error">
            {formError}{' '}
            <Link to="/forgot-password" className="font-medium underline">
              Request a new link
            </Link>
          </Alert>
        )}
        <TextField
          label="New password"
          type="password"
          autoComplete="new-password"
          error={errors.new_password?.message}
          {...register('new_password')}
        />
        <TextField
          label="Confirm new password"
          type="password"
          autoComplete="new-password"
          error={errors.confirm_password?.message}
          {...register('confirm_password')}
        />
        <Button type="submit" className="w-full" loading={isSubmitting}>
          Change password
        </Button>
      </form>
    </AuthPage>
  );
}
