/** Response and request shapes of the DeskFlow API (/api/v1/). */

export interface Paginated<T> {
  count: number;
  next: string | null;
  previous: string | null;
  results: T[];
}

export interface Detail {
  detail: string;
}

export interface TokenPair {
  access: string;
  refresh: string;
}

export interface CurrentUser {
  id: number;
  email: string;
  first_name: string;
  last_name: string;
  is_active: boolean;
  date_joined: string;
}

export type MembershipRole = 'ADMIN' | 'AGENT' | 'CUSTOMER';
export type EmployeeRole = Exclude<MembershipRole, 'CUSTOMER'>;

export interface OrganizationSummary {
  name: string;
  slug: string;
}

export interface CurrentMembership {
  id: number;
  role: MembershipRole;
  organization: OrganizationSummary;
}

export interface OrganizationLinks extends OrganizationSummary {
  email: string;
  portal_url: string;
}

export interface RegistrationRequest {
  company_name: string;
  company_email: string;
  contact_number?: string;
  website?: string;
  admin_first_name: string;
  admin_last_name: string;
  admin_email: string;
  password: string;
  confirm_password: string;
}

export interface RegistrationResponse {
  message: string;
  organization: OrganizationLinks;
  admin: { email: string; verification_required: boolean };
}

export interface InvitationAcceptance {
  message: string;
  organization: OrganizationLinks;
  role: EmployeeRole;
}

export interface Person {
  id: number;
  email: string;
  first_name: string;
  last_name: string;
}

export interface Employee extends Person {
  role: EmployeeRole;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export type InvitationStatus = 'PENDING' | 'ACCEPTED' | 'EXPIRED' | 'REVOKED';

export interface Invitation {
  id: number;
  email: string;
  role: EmployeeRole;
  status: InvitationStatus;
  invited_by: string | null;
  expires_at: string;
  accepted_at: string | null;
  revoked_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface CategorySummary {
  id: number;
  name: string;
}

export interface Category extends CategorySummary {
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export type TicketStatus = 'OPEN' | 'IN_PROGRESS' | 'WAITING_ON_CUSTOMER' | 'RESOLVED' | 'CLOSED';
export type TicketPriority = 'LOW' | 'MEDIUM' | 'HIGH' | 'URGENT';

export interface Attachment {
  id: number;
  original_name: string;
  content_type: string;
  size: number;
  created_at: string;
}

export interface StaffTicketSummary {
  number: number;
  subject: string;
  status: TicketStatus;
  priority: TicketPriority;
  category: CategorySummary | null;
  customer: Person;
  assigned_to: Person | null;
  created_at: string;
  updated_at: string;
}

export interface StaffComment {
  id: number;
  author: Person;
  body: string;
  is_internal: boolean;
  created_at: string;
  attachments: Attachment[];
}

export interface StaffTicket extends StaffTicketSummary {
  description: string;
  attachments: Attachment[];
  comments: StaffComment[];
}

export interface StaffTicketChanges {
  status?: TicketStatus;
  priority?: TicketPriority;
  category?: number | null;
  assigned_to?: number | null;
}

export type TicketEvent =
  | 'CREATED'
  | 'STATUS_CHANGED'
  | 'PRIORITY_CHANGED'
  | 'ASSIGNEE_CHANGED'
  | 'CATEGORY_CHANGED';

export interface TicketHistoryEntry {
  id: number;
  event: TicketEvent;
  old_value: string;
  new_value: string;
  actor: Person | null;
  created_at: string;
}

export interface CustomerTicketSummary {
  number: number;
  subject: string;
  status: TicketStatus;
  category: CategorySummary | null;
  created_at: string;
  updated_at: string;
}

export interface CustomerComment {
  id: number;
  author_name: string;
  from_support: boolean;
  body: string;
  created_at: string;
  attachments: Attachment[];
}

export interface CustomerTicket extends CustomerTicketSummary {
  description: string;
  attachments: Attachment[];
  comments: CustomerComment[];
}

export interface VisitorRequest {
  email: string;
  first_name: string;
  last_name: string;
  category: number | null;
  subject: string;
  description: string;
}

export interface Notification {
  id: number;
  event_type: string;
  title: string;
  message: string;
  ticket_number: number | null;
  is_read: boolean;
  read_at: string | null;
  created_at: string;
}

export interface NotificationPreferences {
  in_app_enabled: boolean;
  email_enabled: boolean;
}

export interface AutomationSettings {
  is_enabled: boolean;
  category_auto_assignment_enabled: boolean;
  sla_enabled: boolean;
  first_response_sla_minutes: number;
  resolution_sla_minutes: number;
  sla_escalation_enabled: boolean;
  customer_reminders_enabled: boolean;
  customer_waiting_reminder_minutes: number;
  auto_close_enabled: boolean;
  auto_close_resolved_after_days: number;
  updated_at: string;
}

export interface AssignmentRule {
  id: number;
  category: CategorySummary;
  assignee: Person;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}
