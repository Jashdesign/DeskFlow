import './index.css';

import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { createBrowserRouter } from 'react-router';
import { RouterProvider } from 'react-router/dom';

import { AppProviders } from '@/App';
import { ROOT_DOMAIN } from '@/config/env';
import { resolveSite } from '@/config/site';
import { watchTheme } from '@/lib/theme';
import { createQueryClient } from '@/queryClient';
import { buildRoutes } from '@/routes';

const site = resolveSite(window.location.hostname, ROOT_DOMAIN);
const router = createBrowserRouter(buildRoutes(site));
const queryClient = createQueryClient();
watchTheme();

const root = document.getElementById('root');
if (!root) throw new Error('The page has no #root element.');

createRoot(root).render(
  <StrictMode>
    <AppProviders site={site} queryClient={queryClient}>
      <RouterProvider router={router} />
    </AppProviders>
  </StrictMode>,
);
