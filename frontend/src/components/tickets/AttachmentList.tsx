import { Download, Loader2, Paperclip } from 'lucide-react';
import { useState } from 'react';

import { toApiError } from '@/api/errors';
import type { Attachment } from '@/api/types';
import { useToast } from '@/components/ui/toast';
import { saveBlob } from '@/lib/attachments';
import { formatFileSize } from '@/lib/format';

interface AttachmentListProps {
  attachments: Attachment[];
  /** Fetches the file with the user's token; files are never linked publicly. */
  download: (attachment: Attachment) => Promise<Blob>;
}

export function AttachmentList({ attachments, download }: AttachmentListProps) {
  const toast = useToast();
  const [downloadingId, setDownloadingId] = useState<number | null>(null);

  if (attachments.length === 0) return null;

  async function save(attachment: Attachment) {
    setDownloadingId(attachment.id);
    try {
      saveBlob(await download(attachment), attachment.original_name);
    } catch (error) {
      toast.error(`${attachment.original_name} couldn't be downloaded. ${toApiError(error).message}`);
    } finally {
      setDownloadingId(null);
    }
  }

  return (
    <ul className="mt-3 flex flex-wrap gap-2" aria-label="Attachments">
      {attachments.map((attachment) => (
        <li key={attachment.id}>
          <button
            type="button"
            onClick={() => void save(attachment)}
            disabled={downloadingId === attachment.id}
            aria-label={`Download ${attachment.original_name}`}
            className="group inline-flex max-w-full items-center gap-2 rounded-lg border border-slate-200 bg-surface px-3 py-1.5 text-sm text-slate-700 hover:border-brand-300 hover:bg-brand-50"
          >
            <Paperclip className="size-4 shrink-0 text-slate-400" aria-hidden />
            <span className="truncate">{attachment.original_name}</span>
            <span className="shrink-0 text-xs text-slate-500">{formatFileSize(attachment.size)}</span>
            {downloadingId === attachment.id ? (
              <Loader2 className="size-4 shrink-0 animate-spin text-brand-600" aria-hidden />
            ) : (
              <Download className="size-4 shrink-0 text-slate-400 group-hover:text-brand-600" aria-hidden />
            )}
          </button>
        </li>
      ))}
    </ul>
  );
}
