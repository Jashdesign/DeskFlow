import type {
  AutomationSettings,
  CurrentMembership,
  CurrentUser,
  CustomerTicket,
  MembershipRole,
  Notification,
  Paginated,
  Person,
  StaffTicket,
} from '@/api/types';

export const organization = { name: 'Acme Support', slug: 'acme' };

export const adminUser: CurrentUser = {
  id: 1,
  email: 'alex@acme.test',
  first_name: 'Alex',
  last_name: 'Admin',
  is_active: true,
  date_joined: '2026-01-05T09:00:00Z',
};

export const customerUser: CurrentUser = {
  id: 2,
  email: 'casey@example.test',
  first_name: 'Casey',
  last_name: 'Customer',
  is_active: true,
  date_joined: '2026-02-01T09:00:00Z',
};

/** Membership IDs: 10 for the signed-in staff member, 30 for the customer. */
export function membership(role: MembershipRole, id = role === 'CUSTOMER' ? 30 : 10): CurrentMembership {
  return { id, role, organization };
}

export const admin: Person = { id: 10, email: 'alex@acme.test', first_name: 'Alex', last_name: 'Admin' };
export const agent: Person = { id: 11, email: 'sam@acme.test', first_name: 'Sam', last_name: 'Agent' };
export const customer: Person = { id: 30, email: 'casey@example.test', first_name: 'Casey', last_name: 'Customer' };

export function paginated<T>(results: T[], count = results.length): Paginated<T> {
  return { count, next: null, previous: null, results };
}

export function staffTicket(overrides: Partial<StaffTicket> = {}): StaffTicket {
  return {
    number: 7,
    subject: 'Printer offline',
    description: 'The office printer stopped working.',
    status: 'OPEN',
    priority: 'HIGH',
    category: { id: 3, name: 'Hardware' },
    customer,
    assigned_to: null,
    created_at: '2026-12-01T10:00:00Z',
    updated_at: '2026-12-02T10:00:00Z',
    attachments: [],
    comments: [],
    ...overrides,
  };
}

export function customerTicket(overrides: Partial<CustomerTicket> = {}): CustomerTicket {
  return {
    number: 7,
    subject: 'Printer offline',
    description: 'The office printer stopped working.',
    status: 'OPEN',
    category: { id: 3, name: 'Hardware' },
    created_at: '2026-12-01T10:00:00Z',
    updated_at: '2026-12-02T10:00:00Z',
    attachments: [],
    comments: [],
    ...overrides,
  };
}

export function notification(overrides: Partial<Notification> = {}): Notification {
  return {
    id: 1,
    event_type: 'TICKET_ASSIGNED',
    title: 'Ticket #7 was assigned to you',
    message: 'Printer offline',
    ticket_number: 7,
    is_read: false,
    read_at: null,
    created_at: '2026-12-02T10:00:00Z',
    ...overrides,
  };
}

export const automationSettings: AutomationSettings = {
  is_enabled: true,
  category_auto_assignment_enabled: true,
  sla_enabled: true,
  first_response_sla_minutes: 1440,
  resolution_sla_minutes: 7200,
  sla_escalation_enabled: true,
  customer_reminders_enabled: true,
  customer_waiting_reminder_minutes: 2880,
  auto_close_enabled: false,
  auto_close_resolved_after_days: 7,
  updated_at: '2026-12-01T10:00:00Z',
};
