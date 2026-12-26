import { Paperclip, X } from 'lucide-react';
import { useId, useRef, useState } from 'react';

import { buttonStyles } from '@/components/ui/styles';
import { ATTACHMENT_ACCEPT, MAX_ATTACHMENTS, attachmentProblem } from '@/lib/attachments';
import { cx } from '@/lib/cx';
import { formatFileSize } from '@/lib/format';

interface FilePickerProps {
  files: File[];
  onChange: (files: File[]) => void;
  /** An error from the API about the files. */
  error?: string | null;
  disabled?: boolean;
}

export function FilePicker({ files, onChange, error, disabled }: FilePickerProps) {
  const id = useId();
  const inputRef = useRef<HTMLInputElement>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const full = files.length >= MAX_ATTACHMENTS;

  function add(selected: File[]) {
    const problems = selected.map(attachmentProblem).filter((message): message is string => Boolean(message));
    let next = [...files, ...selected.filter((file) => !attachmentProblem(file))];
    if (next.length > MAX_ATTACHMENTS) {
      problems.push(`You can attach up to ${MAX_ATTACHMENTS} files.`);
      next = next.slice(0, MAX_ATTACHMENTS);
    }
    setProblem(problems.join(' ') || null);
    onChange(next);
    if (inputRef.current) inputRef.current.value = '';
  }

  const message = problem ?? error;
  return (
    <div>
      <div className="flex flex-wrap items-center gap-3">
        <input
          ref={inputRef}
          id={id}
          type="file"
          multiple
          accept={ATTACHMENT_ACCEPT}
          disabled={disabled || full}
          aria-describedby={`${id}-help`}
          onChange={(event) => add(Array.from(event.target.files ?? []))}
          className="peer sr-only"
        />
        <label
          htmlFor={id}
          className={cx(
            buttonStyles('secondary', 'sm'),
            'cursor-pointer peer-focus-visible:ring-2 peer-focus-visible:ring-brand-500',
            (disabled || full) && 'cursor-not-allowed opacity-50',
          )}
        >
          <Paperclip className="size-4" aria-hidden />
          Attach files
        </label>
        <span id={`${id}-help`} className="text-xs text-slate-500">
          Up to {MAX_ATTACHMENTS} files, 10 MB each: PDF, PNG, JPG, GIF, TXT, CSV, DOCX or XLSX.
        </span>
      </div>
      {files.length > 0 && (
        <ul className="mt-3 space-y-1.5" aria-label="Files to upload">
          {files.map((file, index) => (
            <li
              key={`${file.name}-${index}`}
              className="flex items-center justify-between gap-3 rounded-lg bg-slate-50 px-3 py-1.5 text-sm"
            >
              <span className="min-w-0 truncate text-slate-700">
                {file.name} <span className="text-xs text-slate-500">({formatFileSize(file.size)})</span>
              </span>
              <button
                type="button"
                disabled={disabled}
                onClick={() => {
                  setProblem(null);
                  onChange(files.filter((_, position) => position !== index));
                }}
                aria-label={`Remove ${file.name}`}
                className="rounded p-1 text-slate-400 hover:bg-slate-200 hover:text-slate-600"
              >
                <X className="size-4" aria-hidden />
              </button>
            </li>
          ))}
        </ul>
      )}
      {message && (
        <p role="alert" className="mt-2 text-sm text-red-700">
          {message}
        </p>
      )}
    </div>
  );
}
