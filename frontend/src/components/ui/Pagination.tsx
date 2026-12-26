import { Button } from './Button';

/** The API returns 20 items per page. */
export const PAGE_SIZE = 20;

interface PaginationProps {
  page: number;
  count: number;
  onPageChange: (page: number) => void;
  /** What is counted: the word for one, then for several. */
  noun?: [singular: string, plural: string];
}

export function Pagination({ page, count, onPageChange, noun = ['result', 'results'] }: PaginationProps) {
  const pages = Math.max(1, Math.ceil(count / PAGE_SIZE));
  return (
    <nav aria-label="Pagination" className="flex flex-wrap items-center justify-between gap-3 text-sm text-slate-600">
      <p>
        {count} {count === 1 ? noun[0] : noun[1]}
        {pages > 1 && ` · Page ${page} of ${pages}`}
      </p>
      {pages > 1 && (
        <div className="flex gap-2">
          <Button variant="secondary" size="sm" disabled={page <= 1} onClick={() => onPageChange(page - 1)}>
            Previous
          </Button>
          <Button variant="secondary" size="sm" disabled={page >= pages} onClick={() => onPageChange(page + 1)}>
            Next
          </Button>
        </div>
      )}
    </nav>
  );
}
