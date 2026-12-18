import { zodResolver } from '@hookform/resolvers/zod';
import { useState } from 'react';
import { useForm } from 'react-hook-form';
import { Link } from 'react-router';

import type { CurrentUser } from '@/api/types';
import { Alert } from '@/components/ui/Alert';
import { Button } from '@/components/ui/Button';
import { TextField } from '@/components/ui/Field';

import { useAuth } from './context';
import { type SignInValues, signInErrorMessage, signInSchema } from './sign-in';

interface SignInFormProps {
  onSignedIn: (user: CurrentUser) => void | Promise<void>;
  submitLabel?: string;
  /** Where "Back to sign in" on the forgot-password page should lead. */
  returnTo?: string;
}

export function SignInForm({ onSignedIn, submitLabel = 'Sign in', returnTo }: SignInFormProps) {
  const auth = useAuth();
  const [formError, setFormError] = useState<string | null>(null);
  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<SignInValues>({ resolver: zodResolver(signInSchema), defaultValues: { email: '', password: '' } });

  async function submit(values: SignInValues) {
    setFormError(null);
    let user: CurrentUser;
    try {
      user = await auth.signIn(values.email, values.password);
    } catch (error) {
      setFormError(signInErrorMessage(error));
      return;
    }
    await onSignedIn(user);
  }

  return (
    <form onSubmit={handleSubmit(submit)} noValidate className="space-y-4">
      {formError && <Alert tone="error">{formError}</Alert>}
      <TextField label="Email" type="email" autoComplete="email" error={errors.email?.message} {...register('email')} />
      <TextField
        label="Password"
        type="password"
        autoComplete="current-password"
        error={errors.password?.message}
        {...register('password')}
      />
      <div className="flex flex-wrap items-center justify-between gap-4">
        <Link
          to="/forgot-password"
          state={returnTo ? { back: returnTo } : undefined}
          className="text-sm font-medium text-brand-700 hover:underline"
        >
          Forgot your password?
        </Link>
        <Button type="submit" loading={isSubmitting}>
          {submitLabel}
        </Button>
      </div>
    </form>
  );
}
