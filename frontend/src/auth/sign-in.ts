import { z } from 'zod';

import { toApiError } from '@/api/errors';

export const signInSchema = z.object({
  email: z.email('Enter a valid email address.'),
  password: z.string().min(1, 'Enter your password.'),
});

export type SignInValues = z.infer<typeof signInSchema>;

/** The login API answers 401 both for a wrong password and for accounts that aren't active yet. */
export function signInErrorMessage(error: unknown) {
  const apiError = toApiError(error);
  if (apiError.status === 401) {
    return "That email and password don't match an active account. New Company Admins need to verify their email first.";
  }
  return apiError.message;
}
