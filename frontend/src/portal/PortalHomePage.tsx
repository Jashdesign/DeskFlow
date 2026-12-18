import { LogIn, MessageSquarePlus } from 'lucide-react';
import { Link, Navigate } from 'react-router';

import { Card } from '@/components/ui/Card';
import { PageLoader } from '@/components/ui/Feedback';
import { buttonStyles } from '@/components/ui/styles';

import { StaffAccountNotice } from './StaffAccountNotice';
import { usePortal } from './context';

export default function PortalHomePage() {
  const { organization, access, path } = usePortal();

  if (access === 'checking') return <PageLoader />;
  if (access === 'customer') return <Navigate to={path('/dashboard')} replace />;

  return (
    <div className="mx-auto max-w-3xl">
      <title>{`${organization.name} support`}</title>
      <div className="py-6 text-center sm:py-10">
        <h1 className="text-3xl font-semibold tracking-tight text-slate-900">How can {organization.name} help?</h1>
        <p className="mt-3 text-slate-600">
          Send a request to the {organization.name} support team and follow the conversation here.
        </p>
      </div>
      {access === 'staff' ? (
        <StaffAccountNotice />
      ) : (
        <div className="grid gap-4 sm:grid-cols-2">
          <Card>
            <MessageSquarePlus className="size-6 text-brand-600" aria-hidden />
            <h2 className="mt-3 font-semibold text-slate-900">Submit a request</h2>
            <p className="mt-1 text-sm text-slate-600">
              {access === 'none'
                ? 'Describe what you need and the support team will get back to you.'
                : "No account needed: we'll email you a link to confirm your request, and you can set a password then."}
            </p>
            <Link to={path('/tickets/new')} className={buttonStyles('primary', 'md', 'mt-4')}>
              New request
            </Link>
          </Card>
          {access === 'signed-out' && (
            <Card>
              <LogIn className="size-6 text-brand-600" aria-hidden />
              <h2 className="mt-3 font-semibold text-slate-900">Follow your tickets</h2>
              <p className="mt-1 text-sm text-slate-600">
                Sign in to see your tickets, reply to the support team and get notified about updates.
              </p>
              <Link to={path('/login')} className={buttonStyles('secondary', 'md', 'mt-4')}>
                Sign in
              </Link>
            </Card>
          )}
          {access === 'none' && (
            <Card>
              <LogIn className="size-6 text-brand-600" aria-hidden />
              <h2 className="mt-3 font-semibold text-slate-900">No tickets yet</h2>
              <p className="mt-1 text-sm text-slate-600">
                You're signed in, but you haven't contacted {organization.name} yet. Your tickets will appear here
                once you send your first request.
              </p>
            </Card>
          )}
        </div>
      )}
    </div>
  );
}
