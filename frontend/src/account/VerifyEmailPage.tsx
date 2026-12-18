import { useMutation } from '@tanstack/react-query';
import { useParams } from 'react-router';

import { toApiError } from '@/api/errors';
import { verifyEmail } from '@/api/organizations';
import { SiteLink } from '@/components/SiteLink';
import { AuthPage } from '@/components/layout/AuthPage';
import { Alert } from '@/components/ui/Alert';
import { Button } from '@/components/ui/Button';
import { buttonStyles } from '@/components/ui/styles';
import { staffHref } from '@/config/site';
import { useSite } from '@/config/site-context';

/**
 * Verification needs a click: some mail scanners open links, and the page
 * must only report success once the API has confirmed it.
 */
export default function VerifyEmailPage() {
  const { token = '' } = useParams();
  const site = useSite();
  const verification = useMutation({ mutationFn: () => verifyEmail(token) });
  const signInLink = (
    <SiteLink href={staffHref(site, '/login')} className={buttonStyles('primary', 'md', 'w-full')}>
      Sign in
    </SiteLink>
  );

  if (verification.isSuccess) {
    return (
      <AuthPage title="Email verified" description={verification.data.detail}>
        {signInLink}
      </AuthPage>
    );
  }

  return (
    <AuthPage
      title="Verify your email"
      description="Confirm your email address to activate your DeskFlow Company Admin account."
    >
      <div className="space-y-4">
        {verification.isError && (
          <Alert tone="error" title="Your email couldn't be verified">
            {toApiError(verification.error).message}
          </Alert>
        )}
        <Button className="w-full" loading={verification.isPending} onClick={() => verification.mutate()}>
          Verify my email
        </Button>
        {verification.isError && (
          <p className="text-center text-sm text-slate-500">
            Already verified?{' '}
            <SiteLink href={staffHref(site, '/login')} className="font-medium text-brand-700 hover:underline">
              Sign in
            </SiteLink>
          </p>
        )}
      </div>
    </AuthPage>
  );
}
