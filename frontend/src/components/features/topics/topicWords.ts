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

/** What the form for a new topic holds. */
export type NewEntryDraft = { title: string; summary: string; marker_keywords: string };
export const EMPTY_DRAFT: NewEntryDraft = { title: '', summary: '', marker_keywords: '' };

/** What a row says when Janus proposes a new text for its page. */
export const proposalNote = (pending: number) => (pending > 0 ? 'new version to check' : null);

/** Rows a list starts with, and how many "more" adds. */
export const FIRST_ROWS = 12;
export const MORE_ROWS = 30;
