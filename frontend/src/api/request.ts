import type { Paginated } from './types';

/** Base path of the staff endpoints of one organization. */
export function organizationPath(slug: string) {
  return `/organizations/${encodeURIComponent(slug)}`;
}

/** Base path of the customer-portal endpoints of one organization. */
export function portalPath(slug: string) {
  return `/public/${encodeURIComponent(slug)}`;
}

/** Drops empty filter values so they are not sent as `?status=`. */
export function queryParams(filters: Record<string, string | number | boolean | null | undefined>) {
  return Object.fromEntries(Object.entries(filters).filter(([, value]) => value !== undefined && value !== null && value !== ''));
}

export function multipart(fields: Record<string, string | boolean | number | null | undefined>, files: File[]) {
  const form = new FormData();
  for (const [key, value] of Object.entries(fields)) {
    if (value !== undefined && value !== null && value !== '') form.append(key, String(value));
  }
  files.forEach((file) => form.append('attachments', file));
  return form;
}

/**
 * Collects a short paginated list (for example the staff members offered as
 * assignees) by page number. DRF's absolute `next` links are not followed.
 */
export async function fetchAllPages<T>(fetchPage: (page: number) => Promise<Paginated<T>>, maxPages = 10) {
  const items: T[] = [];
  for (let page = 1; page <= maxPages; page += 1) {
    const data = await fetchPage(page);
    items.push(...data.results);
    if (!data.next) break;
  }
  return items;
}
