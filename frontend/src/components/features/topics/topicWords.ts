import type { TopicStatus } from '../../../types';

export const statusLabels: Record<TopicStatus, string> = {
  candidate: 'watching',
  active: 'active',
  snoozed: 'snoozed',
  resolved: 'resolved',
  ignored: 'ignored',
};

export const statusBadgeVariant = (status: TopicStatus) => {
  if (status === 'active') {
    return 'success';
  }
  if (status === 'candidate') {
    return 'secondary';
  }
  return 'gray';
};

export const parseMarkerKeywords = (value: string) =>
  value
    .split(',')
    .map((keyword) => keyword.trim())
    .filter((keyword) => keyword.length > 0);
