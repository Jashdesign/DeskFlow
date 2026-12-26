import type { ReactNode } from 'react';

import { Logo } from '@/components/Logo';
import { SiteLink } from '@/components/SiteLink';
import { ThemeMenu } from '@/components/ThemeMenu';
import { publicHref } from '@/config/site';
import { useSite } from '@/config/site-context';

interface AuthPageProps {
  title: string;
  description?: ReactNode;
  children?: ReactNode;
  footer?: ReactNode;
}

/** Centered card used by sign-in, registration and email-link pages. */
export function AuthPage({ title, description, children, footer }: AuthPageProps) {
  const site = useSite();
  return (
    <div className="relative flex min-h-screen flex-col items-center bg-slate-50 px-4 py-10 sm:justify-center">
      <title>{`${title} · DeskFlow`}</title>
      <div className="absolute top-3 right-3">
        <ThemeMenu />
      </div>
      <SiteLink href={publicHref(site, '/')} className="rounded-lg">
        <Logo />
      </SiteLink>
      <main className="mt-8 w-full max-w-md rounded-2xl border border-slate-200 bg-surface p-6 shadow-sm sm:p-8">
        <h1 className="text-xl font-semibold text-slate-900">{title}</h1>
        {description && <div className="mt-2 text-sm leading-6 text-slate-500">{description}</div>}
        {children && <div className="mt-6">{children}</div>}
      </main>
      {footer && <div className="mt-6 text-center text-sm text-slate-600">{footer}</div>}
    </div>
  );
}
