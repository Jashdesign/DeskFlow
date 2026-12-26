import type { ComponentType } from 'react';
import { Navigate, type RouteObject } from 'react-router';

import { StaffTicketLink } from '@/account/StaffTicketLink';
import { NotFound, RootLayout, RouteError } from '@/components/layout/RootLayout';
import { PageLoader } from '@/components/ui/Feedback';
import type { Site } from '@/config/site';
import { PlatformLayout } from '@/platform/PlatformLayout';
import { PortalLayout, RequirePortalSignIn } from '@/portal/PortalLayout';
import { PublicLayout } from '@/public/PublicLayout';
import { RequireAdmin, StaffLayout } from '@/staff/StaffLayout';

/** Loads a page's code only when it is first visited. */
function page(load: () => Promise<{ default: ComponentType }>): RouteObject['lazy'] {
  return async () => ({ Component: (await load()).default });
}

/** Links from DeskFlow's emails, served on every host. */
const accountRoutes: RouteObject[] = [
  { path: 'verify-email/:token', lazy: page(() => import('@/account/VerifyEmailPage')) },
  { path: 'forgot-password', lazy: page(() => import('@/account/ForgotPasswordPage')) },
  { path: 'reset-password/:uid/:token', lazy: page(() => import('@/account/ResetPasswordPage')) },
  { path: 'accept-invitation/:token', lazy: page(() => import('@/account/AcceptInvitationPage')) },
  { path: 'organizations/:organizationSlug/tickets/:ticketNumber', Component: StaffTicketLink },
];

const publicRoutes: RouteObject[] = [
  {
    Component: PublicLayout,
    children: [
      { index: true, lazy: page(() => import('@/public/LandingPage')) },
      { path: 'register', lazy: page(() => import('@/public/RegisterPage')) },
    ],
  },
];

const staffRoutes: RouteObject[] = [
  { path: 'login', lazy: page(() => import('@/staff/StaffLoginPage')) },
  {
    Component: StaffLayout,
    children: [
      { index: true, element: <Navigate to="dashboard" replace /> },
      { path: 'dashboard', lazy: page(() => import('@/staff/DashboardPage')) },
      { path: 'tickets', lazy: page(() => import('@/staff/TicketsPage')) },
      { path: 'tickets/:ticketNumber', lazy: page(() => import('@/staff/TicketDetailPage')) },
      { path: 'notifications', lazy: page(() => import('@/staff/NotificationsPage')) },
      { path: 'team', lazy: page(() => import('@/staff/TeamPage')) },
      { path: 'categories', lazy: page(() => import('@/staff/CategoriesPage')) },
      { path: 'settings/notifications', lazy: page(() => import('@/staff/NotificationSettingsPage')) },
      {
        Component: RequireAdmin,
        children: [
          { path: 'settings/automation', lazy: page(() => import('@/staff/AutomationPage')) },
          { path: 'settings/plan-usage', lazy: page(() => import('@/staff/PlanUsagePage')) },
        ],
      },
    ],
  },
];

const platformRoutes: RouteObject[] = [
  { path: 'login', lazy: page(() => import('@/platform/PlatformLoginPage')) },
  {
    Component: PlatformLayout,
    children: [
      { index: true, element: <Navigate to="dashboard" replace /> },
      { path: 'dashboard', lazy: page(() => import('@/platform/PlatformDashboardPage')) },
      { path: 'organizations', lazy: page(() => import('@/platform/OrganizationsPage')) },
      { path: 'organizations/:organizationId', lazy: page(() => import('@/platform/OrganizationDetailPage')) },
      { path: 'plans', lazy: page(() => import('@/platform/PlansPage')) },
      { path: 'plans/:planId', lazy: page(() => import('@/platform/PlanDetailPage')) },
      { path: 'subscriptions', lazy: page(() => import('@/platform/SubscriptionsPage')) },
      { path: 'subscriptions/:subscriptionId', lazy: page(() => import('@/platform/SubscriptionDetailPage')) },
      { path: 'audit-logs', lazy: page(() => import('@/platform/AuditLogPage')) },
    ],
  },
];

const portalRoutes: RouteObject[] = [
  { index: true, lazy: page(() => import('@/portal/PortalHomePage')) },
  { path: 'login', lazy: page(() => import('@/portal/PortalLoginPage')) },
  { path: 'tickets/new', lazy: page(() => import('@/portal/SubmitTicketPage')) },
  { path: 'confirm-request/:token', lazy: page(() => import('@/portal/ConfirmRequestPage')) },
  {
    Component: RequirePortalSignIn,
    children: [
      { path: 'dashboard', lazy: page(() => import('@/portal/PortalDashboardPage')) },
      { path: 'tickets', lazy: page(() => import('@/portal/PortalTicketsPage')) },
      { path: 'tickets/:ticketNumber', lazy: page(() => import('@/portal/PortalTicketPage')) },
      { path: 'notifications', lazy: page(() => import('@/portal/PortalNotificationsPage')) },
      { path: 'settings/notifications', lazy: page(() => import('@/portal/PortalNotificationSettingsPage')) },
    ],
  },
  { path: '*', Component: NotFound },
];

/**
 * In production each site has its own host and its pages at the root; on a
 * single origin (local development) the staff app lives under /app/,
 * platform administration under /platform/ and each portal under
 * /portal/<slug>/.
 */
function siteRoutes(site: Site): RouteObject[] {
  switch (site.kind) {
    case 'public':
      return [...publicRoutes, ...accountRoutes];
    case 'staff':
      return [...staffRoutes, ...accountRoutes];
    case 'platform':
      return [...platformRoutes, ...accountRoutes];
    case 'portal':
      return [{ Component: PortalLayout, children: portalRoutes }, ...accountRoutes];
    case 'local':
      return [
        ...publicRoutes,
        ...accountRoutes,
        { path: 'app', children: staffRoutes },
        { path: 'platform', children: platformRoutes },
        { path: 'portal/:organizationSlug', Component: PortalLayout, children: portalRoutes },
      ];
  }
}

export function buildRoutes(site: Site): RouteObject[] {
  return [
    {
      path: '/',
      Component: RootLayout,
      // Shown while the first page's code loads.
      HydrateFallback: PageLoader,
      errorElement: <RouteError />,
      children: [...siteRoutes(site), { path: '*', Component: NotFound }],
    },
  ];
}
