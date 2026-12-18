import { type ComponentProps, type ReactNode, useId } from 'react';

import { cx } from '@/lib/cx';

import { controlStyles } from './styles';

interface FieldProps {
  label: string;
  error?: string;
  hint?: ReactNode;
  /** Visually hide the label while keeping it for screen readers. */
  hideLabel?: boolean;
  className?: string;
}

function useFieldIds(id: string | undefined, error?: string, hint?: ReactNode) {
  const generated = useId();
  const fieldId = id ?? generated;
  const describedBy = [hint ? `${fieldId}-hint` : '', error ? `${fieldId}-error` : ''].filter(Boolean).join(' ');
  return { fieldId, describedBy: describedBy || undefined };
}

function FieldText({ fieldId, error, hint }: { fieldId: string; error?: string; hint?: ReactNode }) {
  return (
    <>
      {hint && (
        <p id={`${fieldId}-hint`} className="mt-1.5 text-xs text-slate-500">
          {hint}
        </p>
      )}
      {error && (
        <p id={`${fieldId}-error`} className="mt-1.5 text-sm text-red-600">
          {error}
        </p>
      )}
    </>
  );
}

function Label({ htmlFor, children, hidden }: { htmlFor: string; children: ReactNode; hidden?: boolean }) {
  return (
    <label htmlFor={htmlFor} className={hidden ? 'sr-only' : 'mb-1.5 block text-sm font-medium text-slate-700'}>
      {children}
    </label>
  );
}

export function TextField({ label, error, hint, hideLabel, className, id, ...props }: FieldProps & ComponentProps<'input'>) {
  const { fieldId, describedBy } = useFieldIds(id, error, hint);
  return (
    <div className={className}>
      <Label htmlFor={fieldId} hidden={hideLabel}>
        {label}
      </Label>
      <input
        id={fieldId}
        aria-invalid={error ? true : undefined}
        aria-describedby={describedBy}
        className={controlStyles(Boolean(error), 'h-10')}
        {...props}
      />
      <FieldText fieldId={fieldId} error={error} hint={hint} />
    </div>
  );
}

export function TextAreaField({
  label,
  error,
  hint,
  hideLabel,
  className,
  id,
  rows = 5,
  ...props
}: FieldProps & ComponentProps<'textarea'>) {
  const { fieldId, describedBy } = useFieldIds(id, error, hint);
  return (
    <div className={className}>
      <Label htmlFor={fieldId} hidden={hideLabel}>
        {label}
      </Label>
      <textarea
        id={fieldId}
        rows={rows}
        aria-invalid={error ? true : undefined}
        aria-describedby={describedBy}
        className={controlStyles(Boolean(error), 'py-2 leading-6')}
        {...props}
      />
      <FieldText fieldId={fieldId} error={error} hint={hint} />
    </div>
  );
}

export function SelectField({
  label,
  error,
  hint,
  hideLabel,
  className,
  id,
  children,
  ...props
}: FieldProps & ComponentProps<'select'>) {
  const { fieldId, describedBy } = useFieldIds(id, error, hint);
  return (
    <div className={className}>
      <Label htmlFor={fieldId} hidden={hideLabel}>
        {label}
      </Label>
      <select
        id={fieldId}
        aria-invalid={error ? true : undefined}
        aria-describedby={describedBy}
        className={controlStyles(Boolean(error), cx('h-10 pr-8'))}
        {...props}
      >
        {children}
      </select>
      <FieldText fieldId={fieldId} error={error} hint={hint} />
    </div>
  );
}
