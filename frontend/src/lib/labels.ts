import type {
  AuditAction,
  BillingCycle,
  EmployeeRole,
  InvitationStatus,
  MembershipRole,
  SubscriptionStatus,
  TicketPriority,
  TicketStatus,
} from '@/api/types';

export const TICKET_STATUSES: TicketStatus[] = ['OPEN', 'IN_PROGRESS', 'WAITING_ON_CUSTOMER', 'RESOLVED', 'CLOSED'];

export const STATUS_LABELS: Record<TicketStatus, string> = {
  OPEN: 'Open',
  IN_PROGRESS: 'In progress',
  WAITING_ON_CUSTOMER: 'Waiting on customer',
  RESOLVED: 'Resolved',
  CLOSED: 'Closed',
};

/** The same statuses, worded for the customer who owns the ticket. */
export const CUSTOMER_STATUS_LABELS: Record<TicketStatus, string> = {
  ...STATUS_LABELS,
  WAITING_ON_CUSTOMER: 'Waiting for your reply',
};

export const TICKET_PRIORITIES: TicketPriority[] = ['LOW', 'MEDIUM', 'HIGH', 'URGENT'];

export const PRIORITY_LABELS: Record<TicketPriority, string> = {
  LOW: 'Low',
  MEDIUM: 'Medium',
  HIGH: 'High',
  URGENT: 'Urgent',
};

export const EMPLOYEE_ROLES: EmployeeRole[] = ['ADMIN', 'AGENT'];

export const ROLE_LABELS: Record<MembershipRole, string> = {
  ADMIN: 'Company Admin',
  AGENT: 'Support Agent',
  CUSTOMER: 'Customer',
};

export const INVITATION_STATUSES: InvitationStatus[] = ['PENDING', 'ACCEPTED', 'EXPIRED', 'REVOKED'];

export const INVITATION_STATUS_LABELS: Record<InvitationStatus, string> = {
  PENDING: 'Pending',
  ACCEPTED: 'Accepted',
  EXPIRED: 'Expired',
  REVOKED: 'Revoked',
};

export const SUBSCRIPTION_STATUSES: SubscriptionStatus[] = ['TRIAL', 'ACTIVE', 'PAST_DUE', 'CANCELLED', 'EXPIRED'];

export const SUBSCRIPTION_STATUS_LABELS: Record<SubscriptionStatus, string> = {
  TRIAL: 'Trial',
  ACTIVE: 'Active',
  PAST_DUE: 'Past due',
  CANCELLED: 'Cancelled',
  EXPIRED: 'Expired',
};

export const BILLING_CYCLES: BillingCycle[] = ['MONTHLY', 'YEARLY', 'NONE'];

export const BILLING_CYCLE_LABELS: Record<BillingCycle, string> = {
  MONTHLY: 'Monthly',
  YEARLY: 'Yearly',
  NONE: 'Not billed',
};

export const AUDIT_ACTION_LABELS: Record<AuditAction, string> = {
  ORGANIZATION_ACTIVATED: 'Organization activated',
  ORGANIZATION_SUSPENDED: 'Organization suspended',
  PLAN_CREATED: 'Plan created',
  PLAN_UPDATED: 'Plan updated',
  PLAN_ACTIVATED: 'Plan activated',
  PLAN_DEACTIVATED: 'Plan deactivated',
  PLAN_DELETED: 'Plan deleted',
  DEFAULT_PLAN_CHANGED: 'Default plan changed',
  SUBSCRIPTION_ASSIGNED: 'Subscription assigned',
  SUBSCRIPTION_UPDATED: 'Subscription changed',
  SUBSCRIPTION_CANCELLED: 'Subscription cancelled',
  SUBSCRIPTION_RENEWED: 'Subscription renewed',
};

export const AUDIT_ACTIONS = Object.keys(AUDIT_ACTION_LABELS) as AuditAction[];

/** Readable names for the fields that platform audit entries record. */
export const AUDIT_FIELD_LABELS: Partial<Record<string, string>> = {
  name: 'Name',
  code: 'Code',
  description: 'Description',
  monthly_price: 'Monthly price',
  annual_price: 'Yearly price',
  currency: 'Currency',
  max_staff_members: 'Active staff members',
  max_monthly_tickets: 'Tickets per month',
  max_storage_bytes: 'File storage',
  attachments_enabled: 'Attachments',
  automation_enabled: 'Automation',
  sla_enabled: 'SLA targets',
  is_active: 'Active',
  is_default: 'Default plan',
  default_plan: 'Default plan',
  plan: 'Plan',
  status: 'Status',
  billing_cycle: 'Billing cycle',
  starts_at: 'Starts',
  current_period_start: 'Current period starts',
  current_period_end: 'Current period ends',
  trial_ends_at: 'Trial ends',
  grace_period_ends_at: 'Grace period ends',
  cancel_at_period_end: 'Cancels at the end of the period',
  ended_at: 'Ended',
};
