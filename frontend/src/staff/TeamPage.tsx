import { zodResolver } from '@hookform/resolvers/zod';
import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { MailPlus, MoreHorizontal, RotateCcw, Send, ShieldCheck, UserCheck, UserMinus, UserRound, Users, XCircle } from 'lucide-react';
import { useState } from 'react';
import { useForm } from 'react-hook-form';
import { z } from 'zod';

import { toApiError } from '@/api/errors';
import {
  type MemberFilters,
  changeMemberRole,
  inviteEmployee,
  listInvitations,
  listMembers,
  setMemberActive,
  updateInvitation,
} from '@/api/organizations';
import type { Employee, EmployeeRole, Invitation, InvitationStatus } from '@/api/types';
import { PageHeader } from '@/components/layout/PageHeader';
import { Alert } from '@/components/ui/Alert';
import { Badge, type BadgeTone } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { ConfirmDialog, Dialog } from '@/components/ui/Dialog';
import { EmptyState, PageLoader, QueryError } from '@/components/ui/Feedback';
import { SelectField, TextField } from '@/components/ui/Field';
import { type MenuItem, Menu } from '@/components/ui/Menu';
import { Pagination } from '@/components/ui/Pagination';
import { SearchInput } from '@/components/ui/SearchInput';
import { Tabs } from '@/components/ui/Tabs';
import { useToast } from '@/components/ui/toast';
import { applyApiErrors } from '@/lib/forms';
import { formatDate, formatDateTime, fullName } from '@/lib/format';
import { EMPLOYEE_ROLES, INVITATION_STATUSES, INVITATION_STATUS_LABELS, ROLE_LABELS } from '@/lib/labels';

import { membershipKey, useStaff } from './context';
import { staffKeys } from './queries';

const INVITATION_TONES: Record<InvitationStatus, BadgeTone> = {
  PENDING: 'blue',
  ACCEPTED: 'green',
  EXPIRED: 'amber',
  REVOKED: 'gray',
};

export default function TeamPage() {
  const { isAdmin } = useStaff();
  const [tab, setTab] = useState<'members' | 'invitations'>('members');
  const [inviting, setInviting] = useState(false);

  return (
    <>
      <PageHeader
        title="Team"
        description={
          isAdmin
            ? 'Company Admins and Support Agents of this workspace.'
            : 'Company Admins and Support Agents of this workspace. Only Company Admins can manage the team.'
        }
        actions={
          isAdmin && (
            <Button onClick={() => setInviting(true)}>
              <MailPlus className="size-4" aria-hidden />
              Invite employee
            </Button>
          )
        }
      />
      {isAdmin ? (
        <Tabs
          label="Team sections"
          value={tab}
          onChange={setTab}
          tabs={[
            { id: 'members', label: 'Members' },
            { id: 'invitations', label: 'Invitations' },
          ]}
        >
          {tab === 'members' ? <MembersPanel /> : <InvitationsPanel />}
        </Tabs>
      ) : (
        <MembersPanel />
      )}
      {isAdmin && (
        <InviteDialog
          open={inviting}
          onClose={() => setInviting(false)}
          onInvited={() => {
            setInviting(false);
            setTab('invitations');
          }}
        />
      )}
    </>
  );
}

type MemberAction =
  | { kind: 'role'; member: Employee; role: EmployeeRole }
  | { kind: 'deactivate' | 'reactivate'; member: Employee };

function describeAction(action: MemberAction, isSelf: boolean) {
  const name = fullName(action.member);
  if (action.kind === 'role') {
    const role = ROLE_LABELS[action.role];
    return {
      title: `Make ${isSelf ? 'yourself' : name} a ${role}?`,
      confirm: `Make ${role}`,
      description:
        action.role === 'ADMIN'
          ? `${name} will be able to manage the team, categories and automation settings.`
          : isSelf
            ? 'You will lose access to team management, categories and automation settings straight away.'
            : `${name} will keep working on tickets but can no longer manage the team or settings.`,
    };
  }
  if (action.kind === 'deactivate') {
    return {
      title: `Deactivate ${isSelf ? 'your own access' : name}?`,
      confirm: 'Deactivate',
      description: isSelf
        ? 'You will be signed out of this workspace and need another Company Admin to reactivate you.'
        : `${name} will lose access to this workspace. Their account and past work are kept, and you can reactivate them later.`,
    };
  }
  return {
    title: `Reactivate ${name}?`,
    confirm: 'Reactivate',
    description: `${name} will be able to sign in to this workspace again with their existing account.`,
  };
}

function MembersPanel() {
  const { slug, isAdmin, membership } = useStaff();
  const queryClient = useQueryClient();
  const toast = useToast();
  const [search, setSearch] = useState('');
  const [role, setRole] = useState<EmployeeRole | ''>('');
  const [status, setStatus] = useState<'' | 'active' | 'inactive'>('');
  const [page, setPage] = useState(1);
  const [action, setAction] = useState<MemberAction | null>(null);

  const filters: MemberFilters = {
    search: search.trim() || undefined,
    role: role || undefined,
    is_active: status ? status === 'active' : undefined,
    page,
  };
  const members = useQuery({
    queryKey: [...staffKeys.members(slug), filters],
    queryFn: () => listMembers(slug, filters),
    placeholderData: keepPreviousData,
  });

  const perform = useMutation({
    mutationFn: (next: MemberAction) =>
      next.kind === 'role'
        ? changeMemberRole(slug, next.member.id, next.role)
        : setMemberActive(slug, next.member.id, next.kind === 'reactivate'),
    onSuccess: (updated, done) => {
      setAction(null);
      toast.success(
        done.kind === 'role'
          ? `${fullName(updated)} is now a ${ROLE_LABELS[updated.role]}.`
          : `${fullName(updated)} has been ${done.kind === 'deactivate' ? 'deactivated' : 'reactivated'}.`,
      );
      void queryClient.invalidateQueries({ queryKey: staffKeys.members(slug) });
      void queryClient.invalidateQueries({ queryKey: staffKeys.assignees(slug) });
      // Changing your own role or access changes what this app may show.
      if (done.member.id === membership.id) void queryClient.invalidateQueries({ queryKey: membershipKey(slug) });
    },
  });

  function open(next: MemberAction) {
    perform.reset();
    setAction(next);
  }

  function actionsFor(member: Employee): MenuItem[] {
    const otherRole: EmployeeRole = member.role === 'ADMIN' ? 'AGENT' : 'ADMIN';
    return [
      {
        label: `Make ${ROLE_LABELS[otherRole]}`,
        icon: otherRole === 'ADMIN' ? ShieldCheck : UserRound,
        onSelect: () => open({ kind: 'role', member, role: otherRole }),
      },
      member.is_active
        ? { label: 'Deactivate', icon: UserMinus, danger: true, onSelect: () => open({ kind: 'deactivate', member }) }
        : { label: 'Reactivate', icon: UserCheck, onSelect: () => open({ kind: 'reactivate', member }) },
    ];
  }

  const filtered = Boolean(filters.search || role || status);
  const dialog = action ? describeAction(action, action.member.id === membership.id) : null;

  return (
    <div className="space-y-4">
      <div className="grid gap-3 sm:grid-cols-4">
        <SearchInput
          className="sm:col-span-2"
          label="Search team members"
          placeholder="Name or email"
          value={search}
          onSearch={(value) => {
            setSearch(value);
            setPage(1);
          }}
        />
        <SelectField
          label="Role"
          hideLabel
          value={role}
          onChange={(event) => {
            setRole(event.target.value as EmployeeRole | '');
            setPage(1);
          }}
        >
          <option value="">All roles</option>
          {EMPLOYEE_ROLES.map((option) => (
            <option key={option} value={option}>
              {ROLE_LABELS[option]}
            </option>
          ))}
        </SelectField>
        <SelectField
          label="Status"
          hideLabel
          value={status}
          onChange={(event) => {
            setStatus(event.target.value as '' | 'active' | 'inactive');
            setPage(1);
          }}
        >
          <option value="">Active and deactivated</option>
          <option value="active">Active</option>
          <option value="inactive">Deactivated</option>
        </SelectField>
      </div>

      {members.isPending ? (
        <PageLoader />
      ) : members.isError ? (
        <QueryError error={members.error} onRetry={() => void members.refetch()} />
      ) : members.data.results.length === 0 ? (
        <div className="rounded-xl border border-slate-200 bg-surface">
          <EmptyState icon={Users} title={filtered ? 'No team members match these filters' : 'No team members yet'} />
        </div>
      ) : (
        <div className="overflow-hidden rounded-xl border border-slate-200 bg-surface shadow-sm">
          <ul className="divide-y divide-slate-100">
            {members.data.results.map((member) => (
              <li key={member.id} className="flex flex-wrap items-center gap-x-4 gap-y-2 px-4 py-3">
                <div className="min-w-0 flex-1">
                  <p className="text-sm font-medium text-slate-900">
                    {fullName(member)}
                    {member.id === membership.id && <span className="font-normal text-slate-500"> (you)</span>}
                  </p>
                  <p className="truncate text-sm text-slate-500">{member.email}</p>
                </div>
                <Badge tone={member.role === 'ADMIN' ? 'violet' : 'blue'}>{ROLE_LABELS[member.role]}</Badge>
                <Badge tone={member.is_active ? 'green' : 'gray'}>{member.is_active ? 'Active' : 'Deactivated'}</Badge>
                <p className="hidden w-32 text-sm text-slate-500 md:block">Joined {formatDate(member.created_at)}</p>
                {isAdmin && (
                  <Menu
                    label={`Actions for ${fullName(member)}`}
                    trigger={<MoreHorizontal className="size-5" aria-hidden />}
                    triggerClassName="rounded-md p-1.5 text-slate-500 hover:bg-slate-100 hover:text-slate-800"
                    items={actionsFor(member)}
                  />
                )}
              </li>
            ))}
          </ul>
          <div className="border-t border-slate-100 px-4 py-3">
            <Pagination page={page} count={members.data.count} noun={['team member', 'team members']} onPageChange={setPage} />
          </div>
        </div>
      )}

      {action && dialog && (
        <ConfirmDialog
          open
          title={dialog.title}
          description={dialog.description}
          confirmLabel={dialog.confirm}
          danger={action.kind === 'deactivate'}
          pending={perform.isPending}
          error={perform.isError ? toApiError(perform.error).message : null}
          onConfirm={() => perform.mutate(action)}
          onClose={() => setAction(null)}
        />
      )}
    </div>
  );
}

function InvitationsPanel() {
  const { slug } = useStaff();
  const queryClient = useQueryClient();
  const toast = useToast();
  const [status, setStatus] = useState<InvitationStatus | ''>('');
  const [page, setPage] = useState(1);
  const [revoking, setRevoking] = useState<Invitation | null>(null);

  const filters = { status: status || undefined, page };
  const invitations = useQuery({
    queryKey: [...staffKeys.invitations(slug), filters],
    queryFn: () => listInvitations(slug, filters),
    placeholderData: keepPreviousData,
  });

  const resend = useMutation({
    mutationFn: (invitation: Invitation) => updateInvitation(slug, invitation.id, 'resend'),
    onSuccess: (invitation) => {
      toast.success(`A new invitation link was sent to ${invitation.email}.`);
      void queryClient.invalidateQueries({ queryKey: staffKeys.invitations(slug) });
    },
    onError: (error) => toast.error(toApiError(error).message),
  });
  const revoke = useMutation({
    mutationFn: (invitation: Invitation) => updateInvitation(slug, invitation.id, 'revoke'),
    onSuccess: (invitation) => {
      setRevoking(null);
      toast.success(`The invitation for ${invitation.email} was revoked.`);
      void queryClient.invalidateQueries({ queryKey: staffKeys.invitations(slug) });
    },
  });

  return (
    <div className="space-y-4">
      <div className="grid gap-3 sm:grid-cols-4">
        <SelectField
          label="Invitation status"
          hideLabel
          value={status}
          onChange={(event) => {
            setStatus(event.target.value as InvitationStatus | '');
            setPage(1);
          }}
        >
          <option value="">All invitations</option>
          {INVITATION_STATUSES.map((option) => (
            <option key={option} value={option}>
              {INVITATION_STATUS_LABELS[option]}
            </option>
          ))}
        </SelectField>
      </div>

      {invitations.isPending ? (
        <PageLoader />
      ) : invitations.isError ? (
        <QueryError error={invitations.error} onRetry={() => void invitations.refetch()} />
      ) : invitations.data.results.length === 0 ? (
        <div className="rounded-xl border border-slate-200 bg-surface">
          <EmptyState icon={Send} title={status ? 'No invitations with this status' : 'No invitations sent yet'} />
        </div>
      ) : (
        <div className="overflow-hidden rounded-xl border border-slate-200 bg-surface shadow-sm">
          <ul className="divide-y divide-slate-100">
            {invitations.data.results.map((invitation) => {
              const open = invitation.status === 'PENDING' || invitation.status === 'EXPIRED';
              return (
                <li key={invitation.id} className="flex flex-wrap items-center gap-x-4 gap-y-2 px-4 py-3">
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-sm font-medium text-slate-900">{invitation.email}</p>
                    <p className="text-sm text-slate-500">
                      {ROLE_LABELS[invitation.role]}
                      {invitation.invited_by && ` · Invited by ${invitation.invited_by}`}
                    </p>
                  </div>
                  <div className="text-sm text-slate-500 sm:w-56">
                    <Badge tone={INVITATION_TONES[invitation.status]}>{INVITATION_STATUS_LABELS[invitation.status]}</Badge>
                    <p className="mt-1 text-xs">
                      {invitation.status === 'PENDING' && `Expires ${formatDateTime(invitation.expires_at)}`}
                      {invitation.status === 'EXPIRED' && `Expired ${formatDateTime(invitation.expires_at)}`}
                      {invitation.status === 'ACCEPTED' && invitation.accepted_at && `Accepted ${formatDateTime(invitation.accepted_at)}`}
                      {invitation.status === 'REVOKED' && invitation.revoked_at && `Revoked ${formatDateTime(invitation.revoked_at)}`}
                    </p>
                  </div>
                  {open && (
                    <div className="flex gap-2">
                      <Button
                        variant="secondary"
                        size="sm"
                        loading={resend.isPending && resend.variables.id === invitation.id}
                        disabled={resend.isPending}
                        onClick={() => resend.mutate(invitation)}
                        aria-label={`Resend the invitation for ${invitation.email}`}
                      >
                        <RotateCcw className="size-4" aria-hidden />
                        Resend
                      </Button>
                      <Button
                        variant="ghostDanger"
                        size="sm"
                        onClick={() => {
                          revoke.reset();
                          setRevoking(invitation);
                        }}
                        aria-label={`Revoke the invitation for ${invitation.email}`}
                      >
                        <XCircle className="size-4" aria-hidden />
                        Revoke
                      </Button>
                    </div>
                  )}
                </li>
              );
            })}
          </ul>
          <div className="border-t border-slate-100 px-4 py-3">
            <Pagination page={page} count={invitations.data.count} noun={['invitation', 'invitations']} onPageChange={setPage} />
          </div>
        </div>
      )}

      {revoking && (
        <ConfirmDialog
          open
          title="Revoke this invitation?"
          description={`The link sent to ${revoking.email} will stop working. You can invite them again later.`}
          confirmLabel="Revoke invitation"
          danger
          pending={revoke.isPending}
          error={revoke.isError ? toApiError(revoke.error).message : null}
          onConfirm={() => revoke.mutate(revoking)}
          onClose={() => setRevoking(null)}
        />
      )}
    </div>
  );
}

const inviteSchema = z.object({
  email: z.email('Enter a valid email address.').max(254, 'Use at most 254 characters.'),
  role: z.enum(['ADMIN', 'AGENT']),
});

function InviteDialog({ open, onClose, onInvited }: { open: boolean; onClose: () => void; onInvited: () => void }) {
  const { slug } = useStaff();
  const queryClient = useQueryClient();
  const toast = useToast();
  const [formError, setFormError] = useState<string | null>(null);
  const {
    register,
    handleSubmit,
    reset,
    setError,
    formState: { errors, isSubmitting },
  } = useForm({ resolver: zodResolver(inviteSchema), defaultValues: { email: '', role: 'AGENT' as EmployeeRole } });

  function close() {
    reset();
    setFormError(null);
    onClose();
  }

  async function submit(values: z.infer<typeof inviteSchema>) {
    setFormError(null);
    try {
      const invitation = await inviteEmployee(slug, values);
      toast.success(`Invitation sent to ${invitation.email}.`);
      void queryClient.invalidateQueries({ queryKey: staffKeys.invitations(slug) });
      reset();
      onInvited();
    } catch (error) {
      setFormError(applyApiErrors(error, setError, ['email', 'role']));
    }
  }

  return (
    <Dialog
      open={open}
      onClose={close}
      title="Invite an employee"
      description="They get an email with a link to join this workspace. The link works for 72 hours."
    >
      <form onSubmit={handleSubmit(submit)} noValidate className="space-y-4">
        {formError && <Alert tone="error">{formError}</Alert>}
        <TextField label="Email address" type="email" autoComplete="off" error={errors.email?.message} {...register('email')} />
        <SelectField label="Role" error={errors.role?.message} {...register('role')}>
          {EMPLOYEE_ROLES.map((role) => (
            <option key={role} value={role}>
              {ROLE_LABELS[role]}
            </option>
          ))}
        </SelectField>
        <div className="flex justify-end gap-2 pt-2">
          <Button variant="secondary" onClick={close}>
            Cancel
          </Button>
          <Button type="submit" loading={isSubmitting}>
            Send invitation
          </Button>
        </div>
      </form>
    </Dialog>
  );
}
