import { api } from './client';
import { organizationPath } from './request';
import type { AssignmentRule, AutomationSettings, Paginated } from './types';

export type AutomationSettingsChanges = Partial<Omit<AutomationSettings, 'updated_at'>>;

export async function getAutomationSettings(slug: string) {
  const { data } = await api.get<AutomationSettings>(`${organizationPath(slug)}/automation/settings/`);
  return data;
}

export async function updateAutomationSettings(slug: string, changes: AutomationSettingsChanges) {
  const { data } = await api.patch<AutomationSettings>(`${organizationPath(slug)}/automation/settings/`, changes);
  return data;
}

export async function listAssignmentRules(slug: string, page = 1) {
  const { data } = await api.get<Paginated<AssignmentRule>>(`${organizationPath(slug)}/automation/assignment-rules/`, {
    params: { page },
  });
  return data;
}

export async function createAssignmentRule(slug: string, rule: { category: number; assignee: number; is_active: boolean }) {
  const { data } = await api.post<AssignmentRule>(`${organizationPath(slug)}/automation/assignment-rules/`, rule);
  return data;
}

export async function updateAssignmentRule(
  slug: string,
  ruleId: number,
  changes: { category?: number; assignee?: number; is_active?: boolean },
) {
  const { data } = await api.patch<AssignmentRule>(
    `${organizationPath(slug)}/automation/assignment-rules/${ruleId}/`,
    changes,
  );
  return data;
}

export async function deleteAssignmentRule(slug: string, ruleId: number) {
  await api.delete(`${organizationPath(slug)}/automation/assignment-rules/${ruleId}/`);
}
