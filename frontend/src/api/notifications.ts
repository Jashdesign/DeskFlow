import { api } from './client';
import { organizationPath, portalPath } from './request';
import type { Notification, NotificationPreferences, Paginated } from './types';

/** Staff read their notifications under /organizations/, customers under /public/. */
export interface NotificationScope {
  audience: 'staff' | 'customer';
  slug: string;
}

function basePath({ audience, slug }: NotificationScope) {
  return audience === 'staff' ? organizationPath(slug) : portalPath(slug);
}

export function notificationKeys(scope: NotificationScope) {
  const all = ['notifications', scope.audience, scope.slug] as const;
  return {
    all,
    list: (page: number) => [...all, 'list', page] as const,
    unreadCount: [...all, 'unread-count'] as const,
    preferences: [...all, 'preferences'] as const,
  };
}

export async function listNotifications(scope: NotificationScope, page = 1) {
  const { data } = await api.get<Paginated<Notification>>(`${basePath(scope)}/notifications/`, { params: { page } });
  return data;
}

export async function getUnreadCount(scope: NotificationScope) {
  const { data } = await api.get<{ unread_count: number }>(`${basePath(scope)}/notifications/unread-count/`);
  return data.unread_count;
}

export async function markNotificationRead(scope: NotificationScope, notificationId: number) {
  const { data } = await api.post<Notification>(`${basePath(scope)}/notifications/${notificationId}/read/`);
  return data;
}

export async function markAllNotificationsRead(scope: NotificationScope) {
  const { data } = await api.post<{ updated: number }>(`${basePath(scope)}/notifications/read-all/`);
  return data;
}

export async function getNotificationPreferences(scope: NotificationScope) {
  const { data } = await api.get<NotificationPreferences>(`${basePath(scope)}/notification-preferences/`);
  return data;
}

export async function updateNotificationPreferences(scope: NotificationScope, changes: Partial<NotificationPreferences>) {
  const { data } = await api.patch<NotificationPreferences>(`${basePath(scope)}/notification-preferences/`, changes);
  return data;
}
