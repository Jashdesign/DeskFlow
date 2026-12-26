import { Link, Outlet } from 'react-router';

import { Logo } from '@/components/Logo';
import { SiteLink } from '@/components/SiteLink';
import { ThemeMenu } from '@/components/ThemeMenu';
import { buttonStyles } from '@/components/ui/styles';
import { staffHref } from '@/config/site';
import { useSite } from '@/config/site-context';

const YEAR = new Date().getFullYear();

export function PublicLayout() {
  const site = useSite();
  return (
    <div className="flex min-h-screen flex-col bg-surface">
      <a
        href="#main"
        className="sr-only z-50 rounded-lg bg-surface px-4 py-2 text-sm font-medium shadow focus:not-sr-only focus:fixed focus:top-3 focus:left-3"
      >
        Skip to content
      </a>
      <header className="sticky top-0 z-20 border-b border-slate-200/80 bg-surface/90 backdrop-blur">
        <div className="mx-auto flex h-16 max-w-6xl items-center justify-between gap-4 px-4 sm:px-6">
          <Link to="/" className="rounded-lg">
            <Logo />
          </Link>
          <nav aria-label="Main" className="hidden items-center gap-6 text-sm font-medium text-slate-600 md:flex">
            <Link to="/#features" className="hover:text-slate-900">
              Features
            </Link>
            <Link to="/#how-it-works" className="hover:text-slate-900">
              How it works
            </Link>
            <Link to="/#use-cases" className="hover:text-slate-900">
              Who it's for
            </Link>
          </nav>
          <div className="flex items-center gap-2">
            <ThemeMenu />
            <SiteLink href={staffHref(site, '/login')} className={buttonStyles('ghost', 'sm')}>
              Staff sign in
            </SiteLink>
            <Link to="/register" className={buttonStyles('primary', 'sm')}>
              <span className="sm:hidden">Register</span>
              <span className="hidden sm:inline">Register your company</span>
            </Link>
          </div>
        </div>
      </header>

      <main id="main" className="flex-1">
        <Outlet />
      </main>

      <footer className="border-t border-slate-200 bg-slate-50">
        <div className="mx-auto flex max-w-6xl flex-col gap-6 px-4 py-10 sm:flex-row sm:items-start sm:justify-between sm:px-6">
          <div className="max-w-sm">
            <Logo />
            <p className="mt-3 text-sm text-slate-500">
              A helpdesk for support teams: shared ticket queues, internal notes, a customer portal for every company, and
              automation for assignments and response targets.
            </p>
          </div>
          <nav aria-label="Footer" className="flex flex-col gap-2 text-sm text-slate-600">
            <Link to="/register" className="hover:text-slate-900">
              Register your company
            </Link>
            <SiteLink href={staffHref(site, '/login')} className="hover:text-slate-900">
              Staff sign in
            </SiteLink>
            <Link to="/forgot-password" className="hover:text-slate-900">
              Reset your password
            </Link>
          </nav>
        </div>
        <p className="border-t border-slate-200 py-4 text-center text-xs text-slate-500">© {YEAR} DeskFlow</p>
      </footer>
    </div>
  );
}
