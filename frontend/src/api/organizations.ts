import { api } from './client';
import { organizationPath, portalPath, queryParams } from './request';
import type {
  CurrentMembership,
  Detail,
  Employee,
  EmployeeRole,
  Invitation,
  InvitationAcceptance,
  InvitationStatus,
  OrganizationSummary,
  Paginated,
  RegistrationRequest,
  RegistrationResponse,
  TenantSubscription,
  Usage,
} from './types';

export async function registerCompany(body: RegistrationRequest) {
  const { data } = await api.post<RegistrationResponse>('/organizations/register/', body, { anonymous: true });
  return data;
}

export async function verifyEmail(token: string) {
  const { data } = await api.post<Detail>('/organizations/verify-email/', { token }, { anonymous: true });
  return data;
}

export interface NewEmployeeAccount {
  first_name: string;
  last_name: string;
  password: string;
  confirm_password: string;
}

/**
 * Without account details the signed-in account accepts. With them a new
 * account is created, and no token is sent so the API can't mistake the
 * request for the signed-in account's.
 */
/** Resolves to true while the invitation can still be accepted; otherwise fails with the reason (400). */
export async function checkInvitation(token: string) {
  await api.post('/invitations/check/', { token }, { anonymous: true });
  return true;
}

export async function acceptInvitation(token: string, newAccount?: NewEmployeeAccount) {
  const { data } = await api.post<InvitationAcceptance>(
    '/invitations/accept/',
    { token, ...newAccount },
    { anonymous: Boolean(newAccount) },
  );
  return data;
}

export async function getMembership(slug: string) {
  const { data } = await api.get<CurrentMembership>(`${organizationPath(slug)}/membership/`);
  return data;
}

export async function getPublicOrganization(slug: string) {
  const { data } = await api.get<OrganizationSummary>(`${portalPath(slug)}/organization/`, { anonymous: true });
  return data;
}

export interface MemberFilters {
  search?: string;
  role?: EmployeeRole;
  is_active?: boolean;
  page?: number;
}

export async function listMembers(slug: string, filters: MemberFilters = {}) {
  const { data } = await api.get<Paginated<Employee>>(`${organizationPath(slug)}/members/`, {
    params: queryParams({ ...filters }),
  });
  return data;
}

export async function changeMemberRole(slug: string, memberId: number, role: EmployeeRole) {
  const { data } = await api.patch<Employee>(`${organizationPath(slug)}/members/${memberId}/role/`, { role });
  return data;
}

export async function setMemberActive(slug: string, memberId: number, active: boolean) {
  const action = active ? 'reactivate' : 'deactivate';
  const { data } = await api.post<Employee>(`${organizationPath(slug)}/members/${memberId}/${action}/`);
  return data;
}

export async function listInvitations(slug: string, filters: { status?: InvitationStatus; page?: number } = {}) {
  const { data } = await api.get<Paginated<Invitation>>(`${organizationPath(slug)}/invitations/`, {
    params: queryParams({ ...filters }),
  });
  return data;
}

export async function inviteEmployee(slug: string, body: { email: string; role: EmployeeRole }) {
  const { data } = await api.post<Invitation>(`${organizationPath(slug)}/invitations/`, body);
  return data;
}

export async function updateInvitation(slug: string, invitationId: number, action: 'resend' | 'revoke') {
  const { data } = await api.post<Invitation>(`${organizationPath(slug)}/invitations/${invitationId}/${action}/`);
  return data;
}

/** The workspace's plan and subscription (Company Admins). 404 when no plan is assigned. */
export async function getSubscription(slug: string) {
  const { data } = await api.get<TenantSubscription>(`${organizationPath(slug)}/subscription/`);
  return data;
}

export async function getUsage(slug: string) {
  const { data } = await api.get<Usage>(`${organizationPath(slug)}/usage/`);
  return data;
}
