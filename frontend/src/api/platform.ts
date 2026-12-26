/** DeskFlow's own administration (/api/v1/platform/), for Platform Admins only. */
import { api } from './client';
import { queryParams } from './request';
import type {
  AuditAction,
  AuditLogEntry,
  BillingCycle,
  MembershipRole,
  OrganizationStatusChange,
  Paginated,
  Plan,
  PlanInput,
  PlatformDashboard,
  PlatformMember,
  PlatformOrganization,
  PlatformOrganizationDetail,
  Subscription,
  SubscriptionStatus,
} from './types';

export async function getPlatformDashboard() {
  const { data } = await api.get<PlatformDashboard>('/platform/dashboard/');
  return data;
}

export interface OrganizationFilters {
  search?: string;
  is_active?: boolean;
  plan?: number;
  subscription_status?: SubscriptionStatus | 'NONE';
  ordering?: 'name' | '-name' | 'created_at' | '-created_at';
  page?: number;
}

export async function listOrganizations(filters: OrganizationFilters = {}) {
  const { data } = await api.get<Paginated<PlatformOrganization>>('/platform/organizations/', {
    params: queryParams({ ...filters }),
  });
  return data;
}

export async function getOrganization(id: number) {
  const { data } = await api.get<PlatformOrganizationDetail>(`/platform/organizations/${id}/`);
  return data;
}

export interface PlatformMemberFilters {
  search?: string;
  role?: MembershipRole;
  is_active?: boolean;
  page?: number;
}

export async function listOrganizationMembers(id: number, filters: PlatformMemberFilters = {}) {
  const { data } = await api.get<Paginated<PlatformMember>>(`/platform/organizations/${id}/members/`, {
    params: queryParams({ ...filters }),
  });
  return data;
}

export async function setOrganizationActive(id: number, active: boolean) {
  const action = active ? 'activate' : 'suspend';
  const { data } = await api.post<OrganizationStatusChange>(`/platform/organizations/${id}/${action}/`);
  return data;
}

export async function listPlans(page = 1) {
  const { data } = await api.get<Paginated<Plan>>('/platform/plans/', { params: { page } });
  return data;
}

export async function getPlan(id: number) {
  const { data } = await api.get<Plan>(`/platform/plans/${id}/`);
  return data;
}

export async function createPlan(input: PlanInput) {
  const { data } = await api.post<Plan>('/platform/plans/', input);
  return data;
}

/** Any field but `code`, which can't change after creation. */
export async function updatePlan(id: number, changes: Partial<Omit<PlanInput, 'code'>>) {
  const { data } = await api.patch<Plan>(`/platform/plans/${id}/`, changes);
  return data;
}

export async function deactivatePlan(id: number) {
  const { data } = await api.post<Plan>(`/platform/plans/${id}/deactivate/`);
  return data;
}

export async function deletePlan(id: number) {
  await api.delete(`/platform/plans/${id}/`);
}

export interface SubscriptionFilters {
  search?: string;
  status?: SubscriptionStatus;
  plan?: number;
  billing_cycle?: BillingCycle;
  page?: number;
}

export async function listSubscriptions(filters: SubscriptionFilters = {}) {
  const { data } = await api.get<Paginated<Subscription>>('/platform/subscriptions/', {
    params: queryParams({ ...filters }),
  });
  return data;
}

export async function getSubscription(id: number) {
  const { data } = await api.get<Subscription>(`/platform/subscriptions/${id}/`);
  return data;
}

export interface SubscriptionAssignment {
  organization: number;
  plan: number;
  status: 'TRIAL' | 'ACTIVE';
  billing_cycle: BillingCycle;
  trial_ends_at?: string;
}

export async function assignSubscription(assignment: SubscriptionAssignment) {
  const { data } = await api.post<Subscription>('/platform/subscriptions/', assignment);
  return data;
}

export interface SubscriptionChanges {
  plan?: number;
  status?: SubscriptionStatus;
  billing_cycle?: BillingCycle;
  current_period_start?: string | null;
  current_period_end?: string | null;
  trial_ends_at?: string;
  grace_period_ends_at?: string | null;
}

export async function updateSubscription(id: number, changes: SubscriptionChanges) {
  const { data } = await api.patch<Subscription>(`/platform/subscriptions/${id}/`, changes);
  return data;
}

export async function cancelSubscription(id: number, atPeriodEnd: boolean) {
  const { data } = await api.post<Subscription>(`/platform/subscriptions/${id}/cancel/`, { at_period_end: atPeriodEnd });
  return data;
}

export async function renewSubscription(id: number) {
  const { data } = await api.post<Subscription>(`/platform/subscriptions/${id}/renew/`);
  return data;
}

export interface AuditLogFilters {
  action?: AuditAction;
  organization?: number;
  created_after?: string;
  created_before?: string;
  page?: number;
}

export async function listAuditLogs(filters: AuditLogFilters = {}) {
  const { data } = await api.get<Paginated<AuditLogEntry>>('/platform/audit-logs/', {
    params: queryParams({ ...filters }),
  });
  return data;
}
