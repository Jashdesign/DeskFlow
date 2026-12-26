import { z } from 'zod';

import { toApiError } from '@/api/errors';

export const signInSchema = z.object({
  email: z.email('Enter a valid email address.'),
  password: z.string().min(1, 'Enter your password.'),
});

export type SignInValues = z.infer<typeof signInSchema>;

/**
 * The login API answers 401 both for a wrong password and for accounts that
 * aren't active yet. Only staff sign-in mentions verification, which only new
 * Company Admins need.
 */
export function signInErrorMessage(error: unknown, { forStaff = false } = {}) {
  const apiError = toApiError(error);
  if (apiError.status === 401) {
    const message = "That email and password don't match an active account.";
    return forStaff ? `${message} New Company Admins need to verify their email first.` : message;
  }
  return apiError.message;
}
