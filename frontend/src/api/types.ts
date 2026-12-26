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

export type SubscriptionStatus = 'TRIAL' | 'ACTIVE' | 'PAST_DUE' | 'CANCELLED' | 'EXPIRED';
export type BillingCycle = 'MONTHLY' | 'YEARLY' | 'NONE';

/** For each limit, null means unlimited and 0 means none. */
export interface PlanTerms {
  name: string;
  code: string;
  description: string;
  /** Decimal strings such as "19.00"; informational only, DeskFlow takes no payments. */
  monthly_price: string | null;
  annual_price: string | null;
  currency: string;
  max_staff_members: number | null;
  max_monthly_tickets: number | null;
  max_storage_bytes: number | null;
  attachments_enabled: boolean;
  automation_enabled: boolean;
  sla_enabled: boolean;
}

export interface PlanInput extends PlanTerms {
  is_active: boolean;
  is_default: boolean;
}

export interface Plan extends PlanInput {
  id: number;
  subscription_count: number;
  created_at: string;
  updated_at: string;
}

export interface PlanSummary {
  id: number;
  name: string;
  code: string;
  is_active: boolean;
}

export interface SubscriptionState {
  status: SubscriptionStatus;
  billing_cycle: BillingCycle;
  starts_at: string;
  current_period_start: string | null;
  current_period_end: string | null;
  trial_ends_at: string | null;
  grace_period_ends_at: string | null;
  cancel_at_period_end: boolean;
  ended_at: string | null;
  /** False once the subscription has ended: the organization is then read-only. */
  allows_changes: boolean;
}

/** What a Company Admin sees of their own subscription. */
export interface TenantSubscription extends SubscriptionState {
  plan: PlanTerms;
}

export interface LimitUsage {
  used: number;
  limit: number | null;
}

export interface Usage {
  has_subscription: boolean;
  allows_changes: boolean;
  month_start: string;
  staff_members: LimitUsage & { pending_invitations: number };
  monthly_tickets: LimitUsage;
  storage_bytes: LimitUsage;
  features: { attachments: boolean; automation: boolean; sla: boolean };
}

export interface PlatformOrganizationSummary {
  id: number;
  name: string;
  slug: string;
  is_active: boolean;
}

export interface Subscription extends SubscriptionState {
  id: number;
  organization: PlatformOrganizationSummary;
  plan: PlanSummary;
  created_at: string;
  updated_at: string;
}

export interface PlatformOrganization extends PlatformOrganizationSummary {
  email: string;
  created_at: string;
  active_staff_count: number;
  customer_count: number;
  ticket_count: number;
  plan: PlanSummary | null;
  subscription_status: SubscriptionStatus | null;
}

export type AuditAction =
  | 'ORGANIZATION_ACTIVATED'
  | 'ORGANIZATION_SUSPENDED'
  | 'PLAN_CREATED'
  | 'PLAN_UPDATED'
  | 'PLAN_ACTIVATED'
  | 'PLAN_DEACTIVATED'
  | 'PLAN_DELETED'
  | 'DEFAULT_PLAN_CHANGED'
  | 'SUBSCRIPTION_ASSIGNED'
  | 'SUBSCRIPTION_UPDATED'
  | 'SUBSCRIPTION_CANCELLED'
  | 'SUBSCRIPTION_RENEWED';

export type AuditValue = string | number | boolean | null;

export interface AuditLogEntry {
  id: number;
  action: AuditAction;
  target_type: 'ORGANIZATION' | 'PLAN' | 'SUBSCRIPTION';
  target_id: number;
  /** For plan entries, the plan's current name, or the name it had when it was deleted; null otherwise. */
  target_name: string | null;
  /** Null for changes DeskFlow made itself, such as a new organization's default plan. */
  actor: Person | null;
  organization: PlatformOrganizationSummary | null;
  previous_values: Record<string, AuditValue>;
  new_values: Record<string, AuditValue>;
  created_at: string;
}

export interface PlatformOrganizationDetail extends PlatformOrganizationSummary {
  email: string;
  contact_number: string;
  website: string;
  portal_url: string;
  created_at: string;
  updated_at: string;
  subscription: Subscription | null;
  members: { admins: number; agents: number; customers: number; inactive: number };
  tickets: { total: number; open: number; resolved: number; closed: number; created_this_month: number };
  usage: Usage;
  recent_activity: AuditLogEntry[];
}

export interface PlatformMember {
  id: number;
  email: string;
  first_name: string;
  last_name: string;
  role: MembershipRole;
  is_active: boolean;
  account_is_active: boolean;
  joined_at: string;
}

export interface OrganizationStatusChange {
  detail: string;
  changed: boolean;
  organization: PlatformOrganizationSummary;
}

export interface PlatformDashboard {
  month_start: string;
  organizations: { total: number; active: number; suspended: number; without_subscription: number };
  users: { total: number; active: number };
  tickets: { total: number; created_this_month: number };
  subscriptions: Record<Lowercase<SubscriptionStatus>, number>;
  plans: { id: number; name: string; code: string; organizations: number }[];
  recent_activity: AuditLogEntry[];
}
