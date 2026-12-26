import { zodResolver } from '@hookform/resolvers/zod';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { MailCheck } from 'lucide-react';
import { useState } from 'react';
import { type FieldErrors, type UseFormRegisterReturn, useForm } from 'react-hook-form';
import { useNavigate } from 'react-router';
import { z } from 'zod';

import { toApiError } from '@/api/errors';
import { createMyTicket, submitVisitorRequest } from '@/api/portal';
import { listPublicCategories } from '@/api/tickets';
import { PageHeader } from '@/components/layout/PageHeader';
import { FilePicker } from '@/components/tickets/FilePicker';
import { Alert } from '@/components/ui/Alert';
import { Button } from '@/components/ui/Button';
import { Card } from '@/components/ui/Card';
import { PageLoader } from '@/components/ui/Feedback';
import { SelectField, TextAreaField, TextField } from '@/components/ui/Field';
import { useToast } from '@/components/ui/toast';
import { applyApiErrors } from '@/lib/forms';
import { membershipKey } from '@/staff/context';

import { StaffAccountNotice } from './StaffAccountNotice';
import { portalKeys, usePortal } from './context';

const ticketFields = {
  category: z.string(),
  subject: z.string().trim().min(1, 'Enter a subject.').max(200, 'Use at most 200 characters.'),
  description: z.string().trim().min(1, 'Describe what you need help with.'),
};
const ticketSchema = z.object(ticketFields);
const visitorSchema = z.object({
  email: z.email('Enter a valid email address.').max(254, 'Use at most 254 characters.'),
  first_name: z.string().trim().min(1, 'Enter your first name.').max(150, 'Use at most 150 characters.'),
  last_name: z.string().trim().min(1, 'Enter your last name.').max(150, 'Use at most 150 characters.'),
  ...ticketFields,
});
type TicketValues = z.infer<typeof ticketSchema>;
type VisitorValues = z.infer<typeof visitorSchema>;

export default function SubmitTicketPage() {
  const { organization, access } = usePortal();
  return (
    <div className="mx-auto max-w-2xl">
      <PageHeader
        title="New ticket"
        description={`Tell the ${organization.name} support team what you need. The more detail you give, the faster they can help.`}
      />
      {access === 'checking' ? (
        <PageLoader />
      ) : access === 'staff' ? (
        <StaffAccountNotice />
      ) : access === 'signed-out' ? (
        <VisitorRequestForm />
      ) : (
        <CustomerTicketForm />
      )}
    </div>
  );
}

function usePublicCategories() {
  const { slug } = usePortal();
  return useQuery({
    queryKey: portalKeys.categories(slug),
    queryFn: () => listPublicCategories(slug),
    staleTime: 5 * 60_000,
  });
}

/** The ticket fields shared by both forms, already registered with the caller's form. */
function TicketFields({
  fields,
  errors,
}: {
  fields: Record<keyof TicketValues, UseFormRegisterReturn>;
  errors: FieldErrors<TicketValues>;
}) {
  const categories = usePublicCategories();
  return (
    <>
      {categories.data && categories.data.length > 0 && (
        <SelectField label="Category" error={errors.category?.message} {...fields.category}>
          <option value="">Not sure / other</option>
          {categories.data.map((category) => (
            <option key={category.id} value={category.id}>
              {category.name}
            </option>
          ))}
        </SelectField>
      )}
      <TextField label="Subject" maxLength={200} error={errors.subject?.message} {...fields.subject} />
      <TextAreaField
        label="Description"
        rows={7}
        error={errors.description?.message}
        hint="Include what happened, what you expected and any error messages."
        {...fields.description}
      />
    </>
  );
}

function VisitorRequestForm() {
  const { slug } = usePortal();
  const [formError, setFormError] = useState<string | null>(null);
  const [sentTo, setSentTo] = useState<{ email: string; detail: string } | null>(null);
  const {
    register,
    handleSubmit,
    setError,
    formState: { errors, isSubmitting },
  } = useForm<VisitorValues>({
    resolver: zodResolver(visitorSchema),
    defaultValues: { email: '', first_name: '', last_name: '', category: '', subject: '', description: '' },
  });

  async function submit(values: VisitorValues) {
    setFormError(null);
    try {
      const { detail } = await submitVisitorRequest(slug, {
        ...values,
        category: values.category ? Number(values.category) : null,
      });
      setSentTo({ email: values.email, detail });
    } catch (error) {
      setFormError(
        applyApiErrors(error, setError, ['email', 'first_name', 'last_name', 'category', 'subject', 'description']),
      );
    }
  }

  if (sentTo) {
    return (
      <Card>
        <div className="flex flex-col items-center py-6 text-center">
          <span className="flex size-12 items-center justify-center rounded-full bg-emerald-50 text-emerald-600">
            <MailCheck className="size-6" aria-hidden />
          </span>
          <h2 className="mt-4 text-lg font-semibold text-slate-900">{sentTo.detail}</h2>
          <p className="mt-2 max-w-md text-sm text-slate-600">
            We sent a link to <span className="font-medium text-slate-900">{sentTo.email}</span>. Your request is only
            sent to the support team after you open the link, within 24 hours. You'll set a password then, or sign in if
            you already have an account.
          </p>
        </div>
      </Card>
    );
  }

  return (
    <Card>
      <form onSubmit={handleSubmit(submit)} noValidate className="space-y-4">
        {formError && <Alert tone="error">{formError}</Alert>}
        <TextField
          label="Email"
          type="email"
          autoComplete="email"
          hint="We'll email you a link to confirm this request."
          error={errors.email?.message}
          {...register('email')}
        />
        <div className="grid gap-4 sm:grid-cols-2">
          <TextField label="First name" autoComplete="given-name" error={errors.first_name?.message} {...register('first_name')} />
          <TextField label="Last name" autoComplete="family-name" error={errors.last_name?.message} {...register('last_name')} />
        </div>
        <TicketFields
          fields={{ category: register('category'), subject: register('subject'), description: register('description') }}
          errors={errors}
        />
        <p className="text-xs text-slate-500">You can add attachments by replying to your ticket once it's confirmed.</p>
        <div className="flex justify-end">
          <Button type="submit" loading={isSubmitting}>
            Send request
          </Button>
        </div>
      </form>
    </Card>
  );
}

function CustomerTicketForm() {
  const { slug, access, path } = usePortal();
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const toast = useToast();
  const [files, setFiles] = useState<File[]>([]);
  const [fileError, setFileError] = useState<string | null>(null);
  const [formError, setFormError] = useState<string | null>(null);
  const {
    register,
    handleSubmit,
    setError,
    formState: { errors, isSubmitting },
  } = useForm<TicketValues>({
    resolver: zodResolver(ticketSchema),
    defaultValues: { category: '', subject: '', description: '' },
  });

  async function submit(values: TicketValues) {
    setFormError(null);
    setFileError(null);
    try {
      const ticket = await createMyTicket(slug, {
        ...values,
        category: values.category ? Number(values.category) : null,
        files,
      });
      queryClient.setQueryData(portalKeys.ticket(slug, ticket.number), ticket);
      void queryClient.invalidateQueries({ queryKey: portalKeys.tickets(slug) });
      // A first ticket makes the account a customer of this organization.
      if (access !== 'customer') void queryClient.invalidateQueries({ queryKey: membershipKey(slug) });
      toast.success(`Ticket #${ticket.number} was created.`);
      void navigate(path(`/tickets/${ticket.number}`));
    } catch (error) {
      const attachments = toApiError(error).fieldErrors.attachments;
      if (attachments) setFileError(attachments.join(' '));
      setFormError(applyApiErrors(error, setError, ['category', 'subject', 'description'], ['attachments']));
    }
  }

  return (
    <Card>
      <form onSubmit={handleSubmit(submit)} noValidate className="space-y-4">
        {formError && <Alert tone="error">{formError}</Alert>}
        <TicketFields
          fields={{ category: register('category'), subject: register('subject'), description: register('description') }}
          errors={errors}
        />
        <FilePicker
          files={files}
          onChange={(next) => {
            setFiles(next);
            setFileError(null);
          }}
          error={fileError}
          disabled={isSubmitting}
        />
        <div className="flex justify-end">
          <Button type="submit" loading={isSubmitting}>
            Create ticket
          </Button>
        </div>
      </form>
    </Card>
  );
}
