/**
 * Which part of DeskFlow this page belongs to.
 *
 * In production every part has its own host under VITE_ROOT_DOMAIN:
 * deskflow.com (public website), app.deskflow.com (staff app),
 * admin.deskflow.com (platform administration) and
 * <organization-slug>.deskflow.com (that organization's customer portal).
 * Without a root domain, or on any other host, everything runs on one
 * origin with path prefixes: / (website), /app/, /platform/ and /portal/<slug>/.
 *
 * A slug only says which portal to show. Access is always decided by the API.
 */
export type Site =
  | { kind: 'local' }
  | { kind: 'public' | 'staff' | 'platform'; rootDomain: string }
  | { kind: 'portal'; rootDomain: string; slug: string };

export const SLUG_PATTERN = /^[a-z0-9]+(?:-[a-z0-9]+)*$/;
const RESERVED_LABELS = new Set(['www', 'app', 'api', 'admin']);

export function resolveSite(hostname: string, rootDomain: string): Site {
  const host = hostname.toLowerCase();
  if (!rootDomain) return { kind: 'local' };
  if (host === rootDomain || host === `www.${rootDomain}`) return { kind: 'public', rootDomain };
  if (host === `app.${rootDomain}`) return { kind: 'staff', rootDomain };
  if (host === `admin.${rootDomain}`) return { kind: 'platform', rootDomain };
  if (host.endsWith(`.${rootDomain}`)) {
    const label = host.slice(0, -(rootDomain.length + 1));
    if (SLUG_PATTERN.test(label) && !RESERVED_LABELS.has(label)) {
      return { kind: 'portal', rootDomain, slug: label };
    }
  }
  return { kind: 'local' };
}

function originFor(rootDomain: string, label?: string) {
  const { protocol, port } = window.location;
  const host = label ? `${label}.${rootDomain}` : rootDomain;
  return `${protocol}//${host}${port ? `:${port}` : ''}`;
}

/** A staff-app path on this site, or a full URL when the staff app is on another host. */
export function staffHref(site: Site, path: string): string {
  if (site.kind === 'local') return `/app${path}`;
  if (site.kind === 'staff') return path;
  return originFor(site.rootDomain, 'app') + path;
}

/** A platform-administration path on this site, or a full URL on another host. */
export function platformHref(site: Site, path: string): string {
  if (site.kind === 'local') return `/platform${path}`;
  if (site.kind === 'platform') return path;
  return originFor(site.rootDomain, 'admin') + path;
}

export function portalHref(site: Site, slug: string, path: string): string {
  if (site.kind === 'local') return `/portal/${slug}${path}`;
  if (site.kind === 'portal' && site.slug === slug) return path;
  return originFor(site.rootDomain, slug) + path;
}

export function publicHref(site: Site, path: string): string {
  if (site.kind === 'local' || site.kind === 'public') return path;
  return originFor(site.rootDomain) + path;
}

export function isExternalHref(href: string) {
  return /^https?:\/\//.test(href);
}
