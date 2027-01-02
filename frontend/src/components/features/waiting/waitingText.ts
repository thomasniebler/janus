import { mailTime, senderName } from '../../../lib/mailText';
import { formatServerDate, formatServerDateTime } from '../../../lib/serverTime';
import type { WaitingItem } from '../../../lib/waitingApi';

type SuggestionType = NonNullable<WaitingItem['suggestion']>['suggestion_type'];

const SUGGESTION_WORDING: Record<SuggestionType, { ask: (title: string) => string; yes: string }> = {
  task: { ask: (title) => `Add “${title}” to your tasks?`, yes: 'Yes, add it' },
  event: { ask: (title) => `Put “${title}” in your calendar?`, yes: 'Yes, add it' },
  task_update: { ask: (title) => `Update the task “${title}”?`, yes: 'Yes, update it' },
  event_update: { ask: (title) => `Update the event “${title}”?`, yes: 'Yes, update it' },
};

/** The question itself. */
export const waitingTitle = (item: WaitingItem): string =>
  item.suggestion ? SUGGESTION_WORDING[item.suggestion.suggestion_type].ask(item.title) : item.title;

const KINDS: Record<WaitingItem['kind'], string> = {
  approval: 'Approval',
  question: 'Question',
  mail: 'Mail that needs an answer',
  planner_suggestion: 'Suggestion',
  coach_question: 'Coach',
  peer_question: 'Another agent asks',
  conversation: 'I have something for you',
  trigger_proposal: 'Suggested automation',
  vacation_proposal: 'Vacation mode',
  memory_check: 'From my memory',
  memory_question: 'For my memory',
};

/** What it is, and since when a thread stands still for it. */
export const waitingKind = (item: WaitingItem): string =>
  item.is_blocking ? `${KINDS[item.kind]}, asked ${mailTime(item.created_at)}` : KINDS[item.kind];

const suggestionDetail = ({ detail, suggestion }: WaitingItem): string => {
  const day = { weekday: 'short', month: 'short', day: 'numeric' } as const;
  const when = suggestion?.all_day
    ? formatServerDate(suggestion.when, day)
    : formatServerDateTime(suggestion?.when, { ...day, hour: '2-digit', minute: '2-digit' });
  const from = suggestion?.sender ? `From a mail by ${senderName(suggestion.sender)}` : null;
  return [when, from, detail].filter(Boolean).join(' · ');
};

/** One line on where it comes from. */
export const waitingDetail = (item: WaitingItem): string => {
  if (item.suggestion) return suggestionDetail(item);
  if (item.kind === 'mail') return `${senderName(item.detail)}, ${mailTime(item.created_at)}`;
  if (item.thread?.is_main) return 'From the main chat';
  if (item.thread && item.thread.title !== item.title) return `From the thread “${item.thread.title}”`;
  return item.detail;
};

/** The words on the buttons for yes and no. */
export const yesNo = (item: WaitingItem): { yes: string; no: string } => {
  if (item.suggestion) return { yes: SUGGESTION_WORDING[item.suggestion.suggestion_type].yes, no: 'No' };
  const isSending = item.approval?.tool_id.endsWith('.send') ?? false;
  return isSending ? { yes: 'Send it', no: 'Don’t send' } : { yes: 'Yes, do it', no: 'Don’t do it' };
};

/** `due_at` → "Due at". */
const argumentLabel = (name: string): string => {
  const words = name.replace(/_/g, ' ').trim();
  return words.charAt(0).toUpperCase() + words.slice(1);
};

/** The arguments of a call as lines to read; empty ones say nothing and are left out. */
export const argumentLines = (args: unknown): Array<{ label: string; value: string }> => {
  if (args === null || typeof args !== 'object' || Array.isArray(args)) {
    return args === null || args === undefined ? [] : [{ label: 'Arguments', value: typeof args === 'string' ? args : JSON.stringify(args) }];
  }
  return Object.entries(args).flatMap(([name, value]) => {
    if (value === null || value === undefined || value === '') return [];
    return [{ label: argumentLabel(name), value: typeof value === 'string' ? value : JSON.stringify(value, null, 2) }];
  });
};
