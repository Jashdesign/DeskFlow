import type { TicketPriority, TicketStatus } from '@/api/types';
import { Badge, type BadgeTone } from '@/components/ui/Badge';
import { CUSTOMER_STATUS_LABELS, PRIORITY_LABELS, STATUS_LABELS } from '@/lib/labels';

const STATUS_TONES: Record<TicketStatus, BadgeTone> = {
  OPEN: 'blue',
  IN_PROGRESS: 'violet',
  WAITING_ON_CUSTOMER: 'amber',
  RESOLVED: 'green',
  CLOSED: 'gray',
};

const PRIORITY_TONES: Record<TicketPriority, BadgeTone> = {
  LOW: 'gray',
  MEDIUM: 'blue',
  HIGH: 'orange',
  URGENT: 'red',
};

export function StatusBadge({ status, forCustomer = false }: { status: TicketStatus; forCustomer?: boolean }) {
  return <Badge tone={STATUS_TONES[status]}>{(forCustomer ? CUSTOMER_STATUS_LABELS : STATUS_LABELS)[status]}</Badge>;
}

export function PriorityBadge({ priority }: { priority: TicketPriority }) {
  return <Badge tone={PRIORITY_TONES[priority]}>{PRIORITY_LABELS[priority]} priority</Badge>;
}
