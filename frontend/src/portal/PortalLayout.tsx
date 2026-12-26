import { useQuery } from '@tanstack/react-query';
import { LifeBuoy, LogIn, LogOut, SlidersHorizontal } from 'lucide-react';
import { type ReactNode, useMemo } from 'react';
import { Link, NavLink, Navigate, Outlet, useLocation, useNavigate, useParams } from 'react-router';

import { errorStatus } from '@/api/errors';
import { getMembership, getPublicOrganization } from '@/api/organizations';
import { useAuth } from '@/auth/context';
import { SiteLink } from '@/components/SiteLink';
import { AuthPage } from '@/components/layout/AuthPage';
import { NotificationBell } from '@/components/notifications/NotificationBell';
import { ThemeMenu } from '@/components/ThemeMenu';
import { Avatar } from '@/components/ui/Avatar';
import { PageLoader, QueryError } from '@/components/ui/Feedback';
import { Menu } from '@/components/ui/Menu';
import { buttonStyles } from '@/components/ui/styles';
import { SLUG_PATTERN, portalHref, publicHref } from '@/config/site';
import { useSite } from '@/config/site-context';
import { cx } from '@/lib/cx';
import { fullName } from '@/lib/format';
import { membershipKey } from '@/staff/context';

import { type PortalAccess, PortalContext, portalKeys, usePortal } from './context';

/** The portal of the organization named by the host (production) or the path (local). */
export function PortalLayout() {
  const site = useSite();
  const { organizationSlug = '' } = useParams();
  const slug = site.kind === 'portal' ? site.slug : organizationSlug;
  if (!SLUG_PATTERN.test(slug)) return <PortalNotFound />;
  return <OrganizationPortal key={slug} slug={slug} />;
}

function PortalNotFound() {
  const site = useSite();
  return (
    <AuthPage
      title="Support portal not found"
      description="There is no active support portal at this address. Check the link you were sent."
    >
      <SiteLink href={publicHref(site, '/')} className={buttonStyles('secondary', 'md', 'w-full')}>
        Go to the DeskFlow website
      </SiteLink>
    </AuthPage>
  );
}

function OrganizationPortal({ slug }: { slug: string }) {
  const site = useSite();
  const auth = useAuth();
  const organization = useQuery({
    queryKey: portalKeys.organization(slug),
    queryFn: () => getPublicOrganization(slug),
    staleTime: 10 * 60_000,
  });
  const signedIn = auth.status === 'signed-in';
  const membership = useQuery({
    queryKey: membershipKey(slug),
    queryFn: () => getMembership(slug),
    enabled: signedIn,
    staleTime: 5 * 60_000,
  });

  let access: PortalAccess = 'checking';
  if (auth.status === 'signed-out') access = 'signed-out';
  else if (signedIn && membership.data) access = membership.data.role === 'CUSTOMER' ? 'customer' : 'staff';
  // 403: signed in, but not a member yet (customers become members with their first ticket).
  else if (signedIn && errorStatus(membership.error) === 403) access = 'none';

  const data = organization.data;
  const context = useMemo(
    () => data && { slug, organization: data, access, path: (to: string) => portalHref(site, slug, to) },
    [data, slug, access, site],
  );

  if (organization.isPending) return <PageLoader />;
  if (organization.isError) {
    if (errorStatus(organization.error) === 404) return <PortalNotFound />;
    return (
      <AuthPage title="This support portal couldn't be loaded">
        <QueryError error={organization.error} onRetry={() => void organization.refetch()} />
      </AuthPage>
    );
  }
  if (!context) return <PageLoader />;

  const membershipFailed = signedIn && membership.isError && access === 'checking';
  return (
    <PortalContext value={context}>
      <PortalShell>
        {membershipFailed ? (
          <QueryError error={membership.error} onRetry={() => void membership.refetch()} />
        ) : (
          <Outlet />
        )}
      </PortalShell>
    </PortalContext>
  );
}

/** Portal pages that need a signed-in account. */
export function RequirePortalSignIn() {
  const auth = useAuth();
  const { path } = usePortal();
  const location = useLocation();
  if (auth.status === 'restoring') return <PageLoader />;
  if (auth.status === 'signed-out') {
    return <Navigate to={path('/login')} replace state={{ from: location.pathname + location.search }} />;
  }
  return <Outlet />;
}

const YEAR = new Date().getFullYear();

function PortalShell({ children }: { children: ReactNode }) {
  const site = useSite();
  const { organization, access, path } = usePortal();
  const links = [
    { to: path('/dashboard'), label: 'Overview', show: access === 'customer' },
    { to: path('/tickets'), label: 'My tickets', show: access === 'customer' },
    { to: path('/tickets/new'), label: 'New ticket', show: access !== 'staff' },
  ].filter((link) => link.show);

  return (
    <div className="flex min-h-screen flex-col bg-slate-50">
      <a
        href="#main"
        className="sr-only z-50 rounded-lg bg-surface px-4 py-2 text-sm font-medium shadow focus:not-sr-only focus:fixed focus:top-3 focus:left-3"
      >
        Skip to content
      </a>
      <header className="sticky top-0 z-20 border-b border-slate-200 bg-surface/95 backdrop-blur">
        <div className="mx-auto flex h-16 max-w-5xl items-center gap-4 px-4 sm:px-6">
          <Link to={path('/')} className="flex min-w-0 items-center gap-2 rounded-lg">
            <span className="flex size-8 shrink-0 items-center justify-center rounded-lg bg-brand-600 text-white">
              <LifeBuoy className="size-5" aria-hidden />
            </span>
            <span className="min-w-0">
              <span className="block truncate text-sm font-semibold text-slate-900">{organization.name}</span>
              <span className="block text-xs text-slate-500">Support</span>
            </span>
          </Link>
          <nav aria-label="Portal" className="ml-auto hidden items-center gap-1 md:flex">
            {links.map((link) => (
              <PortalNavLink key={link.to} to={link.to} label={link.label} />
            ))}
          </nav>
          <div className="ml-auto flex items-center gap-2 md:ml-2">
            <ThemeMenu />
            {access === 'customer' && (
              <NotificationBell
                scope={{ audience: 'customer', slug: organization.slug }}
                ticketHref={(ticketNumber) => path(`/tickets/${ticketNumber}`)}
                allHref={path('/notifications')}
              />
            )}
            <AccountMenu />
          </div>
        </div>
        {links.length > 0 && (
          <nav aria-label="Portal" className="flex gap-1 overflow-x-auto border-t border-slate-100 px-4 py-2 md:hidden">
            {links.map((link) => (
              <PortalNavLink key={link.to} to={link.to} label={link.label} />
            ))}
          </nav>
        )}
      </header>
      <main id="main" className="mx-auto w-full max-w-5xl flex-1 px-4 py-6 sm:px-6 lg:py-8">
        {children}
      </main>
      <footer className="border-t border-slate-200 bg-surface">
        <div className="mx-auto flex max-w-5xl flex-wrap items-center justify-between gap-3 px-4 py-4 text-xs text-slate-500 sm:px-6">
          <p>
            © {YEAR} {organization.name}
          </p>
          <SiteLink href={publicHref(site, '/')} className="hover:text-slate-700">
            Powered by DeskFlow
          </SiteLink>
        </div>
      </footer>
    </div>
  );
}

function PortalNavLink({ to, label }: { to: string; label: string }) {
  return (
    <NavLink
      to={to}
      end
      className={({ isActive }) =>
        cx(
          'rounded-lg px-3 py-1.5 text-sm font-medium whitespace-nowrap',
          isActive ? 'bg-brand-50 text-brand-700' : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900',
        )
      }
    >
      {label}
    </NavLink>
  );
}

function AccountMenu() {
  const auth = useAuth();
  const { access, path } = usePortal();
  const navigate = useNavigate();
  const location = useLocation();

  if (auth.status === 'restoring') return null;
  if (!auth.user) {
    return (
      <Link
        to={path('/login')}
        state={{ from: location.pathname + location.search }}
        className={buttonStyles('secondary', 'sm')}
      >
        <LogIn className="size-4" aria-hidden />
        Sign in
      </Link>
    );
  }

  const name = fullName(auth.user);
  return (
    <Menu
      label="Account menu"
      triggerClassName="flex items-center gap-2 rounded-lg p-1 hover:bg-slate-100 sm:pr-2"
      trigger={
        <>
          <Avatar name={name} />
          <span className="hidden max-w-40 truncate text-sm font-medium text-slate-700 sm:block">{name}</span>
        </>
      }
      header={
        <div className="min-w-0">
          <p className="truncate text-sm font-medium text-slate-900">{name}</p>
          <p className="truncate text-xs text-slate-500">{auth.user.email}</p>
        </div>
      }
      items={[
        ...(access === 'customer'
          ? [
              {
                label: 'Notification preferences',
                icon: SlidersHorizontal,
                onSelect: () => void navigate(path('/settings/notifications')),
              },
            ]
          : []),
        {
          label: 'Sign out',
          icon: LogOut,
          danger: true,
          onSelect: () => void auth.signOut().then(() => navigate(path('/'), { replace: true })),
        },
      ]}
    />
  );
}
