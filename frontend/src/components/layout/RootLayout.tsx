import { Link, Outlet, ScrollRestoration, isRouteErrorResponse, useNavigation, useRouteError } from 'react-router';

import { buttonStyles } from '@/components/ui/styles';

import { AuthPage } from './AuthPage';

export function RootLayout() {
  const navigation = useNavigation();
  return (
    <>
      {navigation.state === 'loading' && (
        <div role="progressbar" aria-label="Loading page" className="fixed inset-x-0 top-0 z-50 h-0.5 animate-pulse bg-brand-500" />
      )}
      <Outlet />
      <ScrollRestoration />
    </>
  );
}

export function RouteError() {
  const error = useRouteError();
  if (isRouteErrorResponse(error) && error.status === 404) return <NotFound />;
  return (
    <AuthPage
      title="Something went wrong"
      description="The page couldn't be displayed. If DeskFlow was just updated, reloading usually fixes this."
    >
      <button type="button" className={buttonStyles('primary', 'md', 'w-full')} onClick={() => window.location.reload()}>
        Reload the page
      </button>
    </AuthPage>
  );
}

export function NotFound() {
  return (
    <AuthPage title="Page not found" description="The link may be incomplete, or the page may have moved.">
      <Link to="/" className={buttonStyles('secondary', 'md', 'w-full')}>
        Go to the home page
      </Link>
    </AuthPage>
  );
}
