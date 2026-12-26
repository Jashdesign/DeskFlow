import { render } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { HttpResponse, http } from 'msw';
// Not 'react-router/dom' (used in main.tsx): under Node it loads a second copy
// of the router, whose context the app's hooks wouldn't see.
import { RouterProvider, createMemoryRouter } from 'react-router';

import { AppProviders } from '@/App';
import { startSession } from '@/api/tokens';
import type { CurrentUser, MembershipRole } from '@/api/types';
import type { Site } from '@/config/site';
import { createQueryClient } from '@/queryClient';
import { buildRoutes } from '@/routes';
import { setWorkspace } from '@/staff/workspace';

import { adminUser, membership } from './fixtures';
import { apiUrl, server } from './server';

/** Renders the whole app at a URL, as main.tsx does. */
export function renderApp(path: string, { site = { kind: 'local' }, state }: { site?: Site; state?: unknown } = {}) {
  const url = new URL(path, 'http://localhost');
  const router = createMemoryRouter(buildRoutes(site), {
    initialEntries: [{ pathname: url.pathname, search: url.search, state }],
  });
  const queryClient = createQueryClient();
  const user = userEvent.setup();
  render(
    <AppProviders site={site} queryClient={queryClient}>
      <RouterProvider router={router} />
    </AppProviders>,
  );
  return { router, user, queryClient };
}

/** Starts the test signed in, as if the tab had been reloaded with a live session. */
export function signInAs(user: CurrentUser = adminUser) {
  startSession({ access: 'test-access', refresh: 'test-refresh' });
  server.use(http.get(apiUrl('/auth/me/'), () => HttpResponse.json(user)));
}

/** Opens the "acme" workspace with the given role (staff app) or membership (portal). */
export function joinOrganization(role: MembershipRole) {
  if (role !== 'CUSTOMER') setWorkspace('acme');
  server.use(http.get(apiUrl('/organizations/acme/membership/'), () => HttpResponse.json(membership(role))));
}
