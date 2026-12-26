import { Lock } from 'lucide-react';
import type { ReactNode } from 'react';

import { Avatar } from '@/components/ui/Avatar';
import { Badge } from '@/components/ui/Badge';
import { cx } from '@/lib/cx';
import { formatDateTime, formatRelative } from '@/lib/format';

interface MessageProps {
  author: string;
  createdAt: string;
  /** Plain text from users: rendered as text, never as HTML, with line breaks kept. */
  body: string;
  internal?: boolean;
  badge?: ReactNode;
  children?: ReactNode;
}

export function Message({ author, createdAt, body, internal = false, badge, children }: MessageProps) {
  return (
    <article
      className={cx(
        'rounded-xl border p-4 shadow-sm',
        internal ? 'border-amber-200 bg-amber-50' : 'border-slate-200 bg-surface',
      )}
    >
      <header className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <Avatar name={author} />
        <p className="text-sm font-semibold text-slate-900">{author}</p>
        {internal && (
          <Badge tone="amber">
            <Lock className="size-3" aria-hidden />
            Internal note
          </Badge>
        )}
        {badge}
        <time dateTime={createdAt} title={formatDateTime(createdAt)} className="text-xs text-slate-500 sm:ml-auto">
          {formatRelative(createdAt)}
        </time>
      </header>
      <p className="mt-3 text-sm leading-6 break-words whitespace-pre-wrap text-slate-800">{body}</p>
      {children}
    </article>
  );
}
