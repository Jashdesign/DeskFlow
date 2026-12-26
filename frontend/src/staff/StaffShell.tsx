import {
  Bell,
  Gauge,
  LayoutDashboard,
  LogOut,
  Menu as MenuIcon,
  Repeat,
  SlidersHorizontal,
  Tags,
  Ticket,
  Users,
  Workflow,
  X,
} from 'lucide-react';
import { type ComponentType, type ReactNode, useRef, useState } from 'react';
import { Link, NavLink, useNavigate } from 'react-router';

import { useAuth } from '@/auth/context';
import { Logo } from '@/components/Logo';
import { NotificationBell } from '@/components/notifications/NotificationBell';
import { ThemeMenu } from '@/components/ThemeMenu';
import { Avatar } from '@/components/ui/Avatar';
import { Badge } from '@/components/ui/Badge';
import { Menu } from '@/components/ui/Menu';
import { cx } from '@/lib/cx';
import { fullName } from '@/lib/format';
import { ROLE_LABELS } from '@/lib/labels';

import { useStaff } from './context';

interface NavItem {
  to: string;
  label: string;
  icon: ComponentType<{ className?: string }>;
  adminOnly?: boolean;
}

const MAIN_NAV: NavItem[] = [
  { to: '/dashboard', label: 'Dashboard', icon: LayoutDashboard },
  { to: '/tickets', label: 'Tickets', icon: Ticket },
  { to: '/notifications', label: 'Notifications', icon: Bell },
  { to: '/team', label: 'Team', icon: Users },
  { to: '/categories', label: 'Categories', icon: Tags },
];

const SETTINGS_NAV: NavItem[] = [
  { to: '/settings/notifications', label: 'Notification preferences', icon: SlidersHorizontal },
  { to: '/settings/automation', label: 'Automation', icon: Workflow, adminOnly: true },
  { to: '/settings/plan-usage', label: 'Plan & usage', icon: Gauge, adminOnly: true },
];

export function StaffShell({ children }: { children: ReactNode }) {
  const { membership, isAdmin, path } = useStaff();
  const [drawerOpen, setDrawerOpen] = useState(false);
  const drawerRef = useRef<HTMLDialogElement>(null);

  function openDrawer() {
    drawerRef.current?.showModal();
    setDrawerOpen(true);
  }

  function closeDrawer() {
    drawerRef.current?.close();
    setDrawerOpen(false);
  }

  return (
    <div className="min-h-screen bg-slate-50">
      <a
        href="#main"
        className="sr-only z-50 rounded-lg bg-surface px-4 py-2 text-sm font-medium shadow focus:not-sr-only focus:fixed focus:top-3 focus:left-3"
      >
        Skip to content
      </a>

      <aside className="fixed inset-y-0 left-0 hidden w-64 flex-col border-r border-slate-200 bg-surface lg:flex">
        <div className="flex h-16 items-center px-5">
          <Link to={path('/dashboard')} className="rounded-lg">
            <Logo />
          </Link>
        </div>
        <div className="flex-1 overflow-y-auto px-3 py-4"><StaffNavigation /></div>
        <p className="truncate border-t border-slate-100 px-5 py-3 text-xs text-slate-500" title={membership.organization.slug}>
          Workspace: {membership.organization.slug}
        </p>
      </aside>

      <dialog
        ref={drawerRef}
        aria-label="Navigation"
        onClose={() => setDrawerOpen(false)}
        onClick={(event) => event.target === drawerRef.current && closeDrawer()}
        className="m-0 h-full max-h-none w-72 max-w-[85vw] bg-surface p-0 shadow-xl lg:hidden"
      >
        {drawerOpen && (
          <div className="flex h-full flex-col">
            <div className="flex h-16 items-center justify-between border-b border-slate-100 px-4">
              <Logo />
              <button
                type="button"
                onClick={closeDrawer}
                aria-label="Close navigation"
                className="rounded-lg p-2 text-slate-500 hover:bg-slate-100"
              >
                <X className="size-5" aria-hidden />
              </button>
            </div>
            <p className="px-5 pt-4 text-sm font-medium text-slate-900">{membership.organization.name}</p>
            <div className="flex-1 overflow-y-auto px-3 py-4"><StaffNavigation onNavigate={closeDrawer} /></div>
          </div>
        )}
      </dialog>

      <div className="lg:pl-64">
        <header className="sticky top-0 z-20 flex h-16 items-center gap-3 border-b border-slate-200 bg-surface/95 px-4 backdrop-blur sm:px-6 lg:px-8">
          <button
            type="button"
            onClick={openDrawer}
            aria-label="Open navigation"
            className="rounded-lg p-2 text-slate-500 hover:bg-slate-100 lg:hidden"
          >
            <MenuIcon className="size-5" aria-hidden />
          </button>
          <Link to={path('/dashboard')} className="rounded-lg lg:hidden">
            <Logo showName={false} />
          </Link>
          <div className="flex min-w-0 flex-1 items-center gap-2">
            <p className="truncate text-sm font-semibold text-slate-900">{membership.organization.name}</p>
            <Badge tone={isAdmin ? 'brand' : 'gray'} className="hidden sm:inline-flex">
              {ROLE_LABELS[membership.role]}
            </Badge>
          </div>
          <ThemeMenu />
          <NotificationBell
            scope={{ audience: 'staff', slug: membership.organization.slug }}
            ticketHref={(ticketNumber) => path(`/tickets/${ticketNumber}`)}
            allHref={path('/notifications')}
          />
          <UserMenu />
        </header>
        <main id="main" className="w-full px-4 py-6 sm:px-6 lg:px-8 lg:py-8">
          {children}
        </main>
      </div>
    </div>
  );
}

function StaffNavigation({ onNavigate }: { onNavigate?: () => void }) {
  const { isAdmin, path } = useStaff();
  return (
    <nav aria-label="Staff" className="space-y-6">
      <NavSection items={MAIN_NAV} isAdmin={isAdmin} path={path} onNavigate={onNavigate} />
      <div>
        <p className="px-3 text-xs font-semibold tracking-wide text-slate-500 uppercase">Settings</p>
        <NavSection items={SETTINGS_NAV} isAdmin={isAdmin} path={path} onNavigate={onNavigate} className="mt-2" />
      </div>
    </nav>
  );
}

interface NavSectionProps {
  items: NavItem[];
  isAdmin: boolean;
  path: (to: string) => string;
  onNavigate?: () => void;
  className?: string;
}

function NavSection({ items, isAdmin, path, onNavigate, className }: NavSectionProps) {
  return (
    <ul className={cx('space-y-1', className)}>
      {items
        .filter((item) => isAdmin || !item.adminOnly)
        .map(({ to, label, icon: Icon }) => (
          <li key={to}>
            <NavLink
              to={path(to)}
              onClick={onNavigate}
              className={({ isActive }) =>
                cx(
                  'flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium',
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
  );
}

function UserMenu() {
  const auth = useAuth();
  const { membership, path } = useStaff();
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
          <p className="mt-1 text-xs text-slate-500">{ROLE_LABELS[membership.role]}</p>
        </div>
      }
      items={[
        {
          label: 'Notification preferences',
          icon: SlidersHorizontal,
          onSelect: () => void navigate(path('/settings/notifications')),
        },
        { label: 'Switch workspace', icon: Repeat, onSelect: () => void navigate(path('/login')) },
        {
          label: 'Sign out',
          icon: LogOut,
          danger: true,
          onSelect: () =>
            void auth.signOut().then(() => navigate(path('/login'), { replace: true })),
        },
      ]}
    />
  );
}
