import type { SubscriptionStatus } from '@/api/types';
import { SUBSCRIPTION_STATUS_LABELS } from '@/lib/labels';

import { Badge, type BadgeTone } from './ui/Badge';

const TONES: Record<SubscriptionStatus, BadgeTone> = {
  TRIAL: 'blue',
  ACTIVE: 'green',
  PAST_DUE: 'amber',
  CANCELLED: 'gray',
  EXPIRED: 'red',
};

export function SubscriptionStatusBadge({ status }: { status: SubscriptionStatus }) {
  return <Badge tone={TONES[status]}>{SUBSCRIPTION_STATUS_LABELS[status]}</Badge>;
}
