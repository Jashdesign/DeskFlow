import { Building2, CalendarClock, Layers, LayoutDashboard, LogOut, ScrollText, ShieldCheck } from 'lucide-react';
import type { ReactNode } from 'react';
import { Link, NavLink, useNavigate } from 'react-router';

import { useAuth } from '@/auth/context';
import { Logo } from '@/components/Logo';
import { ThemeMenu } from '@/components/ThemeMenu';
import { Avatar } from '@/components/ui/Avatar';
import { Menu } from '@/components/ui/Menu';
import { cx } from '@/lib/cx';
import { fullName } from '@/lib/format';

import { usePlatformPath } from './context';

const NAV = [
  { to: '/dashboard', label: 'Dashboard', icon: LayoutDashboard },
  { to: '/organizations', label: 'Organizations', icon: Building2 },
  { to: '/plans', label: 'Plans', icon: Layers },
  { to: '/subscriptions', label: 'Subscriptions', icon: CalendarClock },
  { to: '/audit-logs', label: 'Audit log', icon: ScrollText },
];

/** One navigation: a sidebar on large screens, a scrolling bar under the header on small ones. */
export function PlatformShell({ children }: { children: ReactNode }) {
  const path = usePlatformPath();
  return (
    <div className="min-h-screen bg-slate-50 lg:pl-64">
      <a
        href="#main"
        className="sr-only z-50 rounded-lg bg-surface px-4 py-2 text-sm font-medium shadow focus:not-sr-only focus:fixed focus:top-3 focus:left-3"
      >
        Skip to content
      </a>

      <header className="sticky top-0 z-20 flex h-16 items-center gap-3 border-b border-slate-200 bg-surface/95 px-4 backdrop-blur sm:px-6 lg:px-8">
        <Link to={path('/dashboard')} className="rounded-lg lg:hidden">
          <Logo showName={false} />
        </Link>
        <p className="flex min-w-0 flex-1 items-center gap-2 text-sm font-semibold text-slate-900">
          <ShieldCheck className="size-4 shrink-0 text-brand-600" aria-hidden />
          <span className="truncate">Platform administration</span>
        </p>
        <ThemeMenu />
        <UserMenu />
      </header>

      <nav
        aria-label="Platform administration"
        className="border-b border-slate-200 bg-surface lg:fixed lg:inset-y-0 lg:left-0 lg:w-64 lg:border-r lg:border-b-0"
      >
        <div className="hidden h-16 items-center px-5 lg:flex">
          <Link to={path('/dashboard')} className="rounded-lg">
            <Logo />
          </Link>
        </div>
        <ul className="flex gap-1 overflow-x-auto px-2 py-2 lg:flex-col lg:px-3 lg:py-4">
          {NAV.map(({ to, label, icon: Icon }) => (
            <li key={to} className="shrink-0">
              <NavLink
                to={path(to)}
                className={({ isActive }) =>
                  cx(
                    'flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium whitespace-nowrap',
                    isActive ? 'bg-brand-50 text-brand-700' : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900',
                  )
                }
              >
                <Icon className="size-4 shrink-0" />
                {label}
              </NavLink>
            </li>
          ))}
        </ul>
      </nav>

      <main id="main" className="w-full px-4 py-6 sm:px-6 lg:px-8 lg:py-8">
        {children}
      </main>
    </div>
  );
}

function UserMenu() {
  const auth = useAuth();
  const path = usePlatformPath();
  const navigate = useNavigate();
  const user = auth.user;
  if (!user) return null;
  const name = fullName(user);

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
          <p className="truncate text-xs text-slate-500">{user.email}</p>
          <p className="mt-1 text-xs text-slate-500">Platform Admin</p>
        </div>
      }
      items={[
        {
          label: 'Sign out',
          icon: LogOut,
          danger: true,
          onSelect: () => void auth.signOut().then(() => navigate(path('/login'), { replace: true })),
        },
      ]}
    />
  );
}
