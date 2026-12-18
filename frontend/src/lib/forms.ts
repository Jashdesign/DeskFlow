import type { FieldValues, Path, UseFormSetError } from 'react-hook-form';

import { toApiError } from '@/api/errors';

/**
 * Puts an API validation error on a form: messages for the given fields
 * appear next to them, and everything else comes back as one form-level
 * message (null when nothing is left to show). Keys in `shownElsewhere`
 * (such as `attachments`) are left to the caller.
 */
export function applyApiErrors<T extends FieldValues>(
  error: unknown,
  setError: UseFormSetError<T>,
  fields: readonly Path<T>[],
  shownElsewhere: readonly string[] = [],
): string | null {
  const apiError = toApiError(error);
  const leftover: string[] = [];
  let shownOnField = false;
  for (const [name, messages] of Object.entries(apiError.fieldErrors)) {
    if (shownElsewhere.includes(name)) {
      shownOnField = true;
      continue;
    }
    const field = fields.find((candidate) => candidate === name);
    if (field) {
      setError(field, { type: 'server', message: messages.join(' ') });
      shownOnField = true;
    } else {
      leftover.push(...messages);
    }
  }
  const formMessages = [apiError.detail, ...apiError.nonFieldErrors, ...leftover].filter(Boolean);
  if (formMessages.length) return formMessages.join(' ');
  return shownOnField ? null : apiError.message;
}
