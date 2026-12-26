import { zodResolver } from '@hookform/resolvers/zod';
import { CheckCircle2, MailCheck } from 'lucide-react';
import { useState } from 'react';
import { useForm } from 'react-hook-form';
import { z } from 'zod';

import { registerCompany } from '@/api/organizations';
import type { RegistrationRequest, RegistrationResponse } from '@/api/types';
import { SiteLink } from '@/components/SiteLink';
import { Alert } from '@/components/ui/Alert';
import { Button } from '@/components/ui/Button';
import { TextField } from '@/components/ui/Field';
import { buttonStyles } from '@/components/ui/styles';
import { staffHref } from '@/config/site';
import { useSite } from '@/config/site-context';
import { applyApiErrors } from '@/lib/forms';

const PHONE_SEPARATORS = /[\s().-]/g;

// Mirrors the API's validation for early feedback; the API stays the authority.
const schema = z
  .object({
    company_name: z.string().trim().min(1, 'Enter your company name.').max(255, 'Use at most 255 characters.'),
    company_email: z.email('Enter a valid email address.').max(254, 'Use at most 254 characters.'),
    contact_number: z
      .string()
      .trim()
      .max(30, 'Use at most 30 characters.')
      .refine(
        (value) => !value || /^\+?\d{7,15}$/.test(value.replace(PHONE_SEPARATORS, '')),
        'Enter a valid phone number: 7 to 15 digits, optionally starting with +.',
      ),
    website: z
      .string()
      .trim()
      .max(200, 'Use at most 200 characters.')
      .refine((value) => !value || /^https?:\/\/\S+\.\S+/.test(value), 'Enter a full web address, starting with https://.'),
    admin_first_name: z.string().trim().min(1, 'Enter your first name.').max(150),
    admin_last_name: z.string().trim().min(1, 'Enter your last name.').max(150),
    admin_email: z.email('Enter a valid email address.').max(254, 'Use at most 254 characters.'),
    password: z.string().min(8, 'Use at least 8 characters.'),
    confirm_password: z.string().min(1, 'Enter the password again.'),
  })
  .refine((values) => values.password === values.confirm_password, {
    path: ['confirm_password'],
    message: 'Passwords do not match.',
  });

type Values = z.infer<typeof schema>;

const FIELDS: (keyof Values)[] = [
  'company_name',
  'company_email',
  'contact_number',
  'website',
  'admin_first_name',
  'admin_last_name',
  'admin_email',
  'password',
  'confirm_password',
];

export default function RegisterPage() {
  const [registration, setRegistration] = useState<RegistrationResponse | null>(null);
  return (
    <div className="bg-slate-50 py-12 sm:py-16">
      <title>Register your company · DeskFlow</title>
      <div className="mx-auto max-w-3xl px-4 sm:px-6">
        {registration ? <RegistrationComplete registration={registration} /> : <RegistrationForm onRegistered={setRegistration} />}
      </div>
    </div>
  );
}

function RegistrationForm({ onRegistered }: { onRegistered: (registration: RegistrationResponse) => void }) {
  const [formError, setFormError] = useState<string | null>(null);
  const {
    register,
    handleSubmit,
    setError,
    formState: { errors, isSubmitting },
  } = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: {
      company_name: '',
      company_email: '',
      contact_number: '',
      website: '',
      admin_first_name: '',
      admin_last_name: '',
      admin_email: '',
      password: '',
      confirm_password: '',
    },
  });

  async function submit(values: Values) {
    setFormError(null);
    const body: RegistrationRequest = { ...values };
    if (!body.contact_number) delete body.contact_number;
    if (!body.website) delete body.website;
    try {
      onRegistered(await registerCompany(body));
      window.scrollTo({ top: 0 });
    } catch (error) {
      setFormError(applyApiErrors(error, setError, FIELDS));
    }
  }

  return (
    <>
      <h1 className="text-3xl font-semibold tracking-tight text-slate-900">Register your company</h1>
      <p className="mt-2 text-slate-600">
        Create your organization and your Company Admin account. We'll email you a link to verify your address before you
        sign in.
      </p>
      <form onSubmit={handleSubmit(submit)} noValidate className="mt-8 space-y-8">
        {formError && <Alert tone="error">{formError}</Alert>}
        <fieldset className="rounded-xl border border-slate-200 bg-surface p-6 shadow-sm">
          <legend className="px-1 text-base font-semibold text-slate-900">Company</legend>
          <div className="mt-2 grid gap-5 sm:grid-cols-2">
            <TextField
              className="sm:col-span-2"
              label="Company name"
              autoComplete="organization"
              error={errors.company_name?.message}
              {...register('company_name')}
            />
            <TextField
              label="Company email"
              type="email"
              autoComplete="email"
              hint="Where customers can reach your support team."
              error={errors.company_email?.message}
              {...register('company_email')}
            />
            <TextField
              label="Contact number (optional)"
              type="tel"
              autoComplete="tel"
              error={errors.contact_number?.message}
              {...register('contact_number')}
            />
            <TextField
              className="sm:col-span-2"
              label="Website (optional)"
              type="url"
              autoComplete="url"
              placeholder="https://"
              error={errors.website?.message}
              {...register('website')}
            />
          </div>
        </fieldset>

        <fieldset className="rounded-xl border border-slate-200 bg-surface p-6 shadow-sm">
          <legend className="px-1 text-base font-semibold text-slate-900">Your Company Admin account</legend>
          <div className="mt-2 grid gap-5 sm:grid-cols-2">
            <TextField
              label="First name"
              autoComplete="given-name"
              error={errors.admin_first_name?.message}
              {...register('admin_first_name')}
            />
            <TextField
              label="Last name"
              autoComplete="family-name"
              error={errors.admin_last_name?.message}
              {...register('admin_last_name')}
            />
            <TextField
              className="sm:col-span-2"
              label="Your email"
              type="email"
              autoComplete="email"
              hint="You'll sign in with this address. It can't already have a DeskFlow account."
              error={errors.admin_email?.message}
              {...register('admin_email')}
            />
            <TextField
              label="Password"
              type="password"
              autoComplete="new-password"
              hint="At least 8 characters. Avoid common or all-number passwords."
              error={errors.password?.message}
              {...register('password')}
            />
            <TextField
              label="Confirm password"
              type="password"
              autoComplete="new-password"
              error={errors.confirm_password?.message}
              {...register('confirm_password')}
            />
          </div>
        </fieldset>

        <div className="flex justify-end">
          <Button type="submit" size="lg" loading={isSubmitting}>
            Register company
          </Button>
        </div>
      </form>
    </>
  );
}

function RegistrationComplete({ registration }: { registration: RegistrationResponse }) {
  const site = useSite();
  const { organization, admin } = registration;
  const portalIsLink = /^https?:\/\//.test(organization.portal_url);
  return (
    <section className="rounded-2xl border border-slate-200 bg-surface p-8 shadow-sm">
      <MailCheck className="size-10 text-brand-600" aria-hidden />
      <h1 className="mt-4 text-2xl font-semibold text-slate-900">Check your email</h1>
      <p className="mt-2 text-slate-600">
        {registration.message} We sent a verification link to <strong className="text-slate-800">{admin.email}</strong>. It's
        valid for 24 hours.
      </p>
      <dl className="mt-6 divide-y divide-slate-100 rounded-xl border border-slate-200">
        <div className="grid gap-1 px-4 py-3 sm:grid-cols-3">
          <dt className="text-sm font-medium text-slate-500">Company</dt>
          <dd className="text-sm text-slate-900 sm:col-span-2">{organization.name}</dd>
        </div>
        <div className="grid gap-1 px-4 py-3 sm:grid-cols-3">
          <dt className="text-sm font-medium text-slate-500">Workspace</dt>
          <dd className="text-sm text-slate-900 sm:col-span-2">
            <code className="rounded bg-slate-100 px-1.5 py-0.5">{organization.slug}</code>
            <span className="mt-1 block text-slate-500">Enter this when you sign in to the staff app.</span>
          </dd>
        </div>
        <div className="grid gap-1 px-4 py-3 sm:grid-cols-3">
          <dt className="text-sm font-medium text-slate-500">Customer portal</dt>
          <dd className="text-sm break-all text-slate-900 sm:col-span-2">
            {portalIsLink ? (
              <a href={organization.portal_url} className="font-medium text-brand-700 hover:underline">
                {organization.portal_url}
              </a>
            ) : (
              organization.portal_url
            )}
            <span className="mt-1 block text-slate-500">Share it with your customers once your team is ready.</span>
          </dd>
        </div>
      </dl>
      <ul className="mt-6 space-y-2 text-sm text-slate-600">
        {['Open the link in the email to verify your address.', 'Sign in with your workspace, email and password.', 'Invite your team and create ticket categories.'].map(
          (step) => (
            <li key={step} className="flex gap-2">
              <CheckCircle2 className="mt-0.5 size-4 shrink-0 text-emerald-500" aria-hidden />
              {step}
            </li>
          ),
        )}
      </ul>
      <SiteLink
        href={`${staffHref(site, '/login')}?workspace=${organization.slug}`}
        className={buttonStyles('primary', 'md', 'mt-8')}
      >
        Go to sign in
      </SiteLink>
    </section>
  );
}
