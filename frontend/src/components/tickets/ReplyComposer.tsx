import { zodResolver } from '@hookform/resolvers/zod';
import { Lock, MessageSquare } from 'lucide-react';
import { useState } from 'react';
import { useForm } from 'react-hook-form';
import { z } from 'zod';

import { toApiError } from '@/api/errors';
import { Alert } from '@/components/ui/Alert';
import { Button } from '@/components/ui/Button';
import { TextAreaField } from '@/components/ui/Field';
import { cx } from '@/lib/cx';

import { FilePicker } from './FilePicker';

const schema = z.object({ body: z.string().trim().min(1, 'Write a message first.') });

export interface Reply {
  body: string;
  isInternal: boolean;
  files: File[];
}

interface ReplyComposerProps {
  onSubmit: (reply: Reply) => Promise<unknown>;
  /** Staff can switch to internal notes, which customers never see. */
  allowInternal?: boolean;
  label?: string;
}

export function ReplyComposer({ onSubmit, allowInternal = false, label = 'Reply' }: ReplyComposerProps) {
  const [isInternal, setIsInternal] = useState(false);
  const [files, setFiles] = useState<File[]>([]);
  const [fileError, setFileError] = useState<string | null>(null);
  const [formError, setFormError] = useState<string | null>(null);
  const {
    register,
    handleSubmit,
    reset,
    setError,
    formState: { errors, isSubmitting },
  } = useForm({ resolver: zodResolver(schema), defaultValues: { body: '' } });

  async function submit({ body }: { body: string }) {
    setFormError(null);
    setFileError(null);
    try {
      await onSubmit({ body, isInternal, files });
      reset();
      setFiles([]);
    } catch (error) {
      const apiError = toApiError(error);
      const { body: bodyErrors, attachments, ...rest } = apiError.fieldErrors;
      if (bodyErrors) setError('body', { message: bodyErrors.join(' ') });
      if (attachments) setFileError(attachments.join(' '));
      const other = [apiError.detail, ...apiError.nonFieldErrors, ...Object.values(rest).flat()].filter(Boolean);
      if (other.length) setFormError(other.join(' '));
      else if (!bodyErrors && !attachments) setFormError(apiError.message);
    }
  }

  return (
    <form
      onSubmit={handleSubmit(submit)}
      noValidate
      className={cx(
        'rounded-xl border p-4 shadow-sm',
        isInternal ? 'border-amber-300 bg-amber-50' : 'border-slate-200 bg-surface',
      )}
    >
      {allowInternal && (
        <div role="group" aria-label="Message type" className="mb-3 inline-flex rounded-lg bg-slate-100 p-1 text-sm">
          <button
            type="button"
            aria-pressed={!isInternal}
            onClick={() => setIsInternal(false)}
            className={cx(
              'inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 font-medium',
              !isInternal ? 'bg-surface text-slate-900 shadow-sm' : 'text-slate-600 hover:text-slate-900',
            )}
          >
            <MessageSquare className="size-4" aria-hidden />
            Reply to customer
          </button>
          <button
            type="button"
            aria-pressed={isInternal}
            onClick={() => setIsInternal(true)}
            className={cx(
              'inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 font-medium',
              isInternal ? 'bg-surface text-amber-800 shadow-sm' : 'text-slate-600 hover:text-slate-900',
            )}
          >
            <Lock className="size-4" aria-hidden />
            Internal note
          </button>
        </div>
      )}
      {formError && (
        <Alert tone="error" className="mb-3">
          {formError}
        </Alert>
      )}
      <TextAreaField
        label={isInternal ? 'Internal note' : label}
        hideLabel={allowInternal}
        rows={4}
        placeholder={isInternal ? 'Only your team can see internal notes.' : 'Write your reply…'}
        error={errors.body?.message}
        {...register('body')}
      />
      <div className="mt-3 flex flex-wrap items-end justify-between gap-3">
        <FilePicker
          files={files}
          onChange={(next) => {
            setFiles(next);
            setFileError(null);
          }}
          error={fileError}
          disabled={isSubmitting}
        />
        <Button type="submit" loading={isSubmitting} className={cx(isInternal && 'bg-amber-600 hover:bg-amber-700 dark:hover:bg-amber-500')}>
          {isInternal ? 'Add internal note' : 'Send reply'}
        </Button>
      </div>
    </form>
  );
}
