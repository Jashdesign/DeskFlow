import type { EmployeeRole, InvitationStatus, MembershipRole, TicketPriority, TicketStatus } from '@/api/types';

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
