import { useQuery } from '@tanstack/react-query';

import type { ChatMessage } from '../../contexts/chatSession';
import type { ChatVisit } from '../../lib/chatVisit';
import { episodeApi, type Episode } from '../../lib/episodeApi';
import { parseServerDate } from '../../lib/serverTime';
import { hasOpenQuestion } from '../../lib/uiBlocks';
import type { ConversationSummary } from '../../types';
import type { PlacedThread } from './chatThreads';
import { conversationsQueryKey } from './janusConversations';

/** Under the conversations, so everything that refreshes them refreshes the lines too. */
export const episodesQueryKey = [...conversationsQueryKey, 'episodes'] as const;

/** The finished work that has not faded from the main chat; nothing outside it. */
export const useEpisodes = (isMain: boolean): Episode[] =>
  useQuery({
    queryKey: episodesQueryKey,
    queryFn: async () => (await episodeApi.list()).data,
    enabled: isMain,
  }).data ?? [];

/** Messages the main chat shows above what is new, and when nothing is new. */
export const KEPT_ABOVE_NEW = 4;
export const KEPT_WITHOUT_NEW = 6;
/** Messages one step up brings back. */
export const EARLIER_STEP = 20;

/** One thing the transcript shows, top to bottom. */
export type TranscriptRow =
  | { kind: 'message'; index: number; message: ChatMessage }
  | { kind: 'card' | 'report'; thread: ConversationSummary }
  /** A done thread the user has seen: one line instead of its card and report. */
  | { kind: 'line'; thread: ConversationSummary }
  | { kind: 'divider'; count: number; since: number };

export interface TranscriptWindow {
  rows: TranscriptRow[];
  /** Loaded messages above the first one shown. */
  hidden: number;
  /** The id of the first message shown, when it is a stored one. */
  firstMessageId: number | null;
  /** Threads that have a row. */
  threadIds: Set<number>;
}

const time = (value: string | null | undefined) => parseServerDate(value)?.getTime() ?? null;

type Item = { row: TranscriptRow; at: number | null; index: number };

/** A done thread the user knows about: seen, and not finished during this look. */
const isSettled = (thread: ConversationSummary, visit: ChatVisit | null): boolean => {
  const doneAt = time(thread.done_at);
  if (doneAt == null || thread.unread || thread.close_asked) return false;
  if (thread.report && hasOpenQuestion(thread.report.ui_blocks)) return false;
  return visit == null || doneAt <= visit.until;
};

const isNewAt = (at: number | null, visit: ChatVisit | null): boolean =>
  visit?.since != null && at != null && at > visit.since && at <= visit.until;

/**
 * What a chat shows of its loaded messages and placed threads. A thread or a chat outside the main
 * chat shows all of them. The main chat opens short: a line where the new part begins with a few
 * messages above it (or the last few when nothing is new), `extra` more for every step up; and a done
 * thread the user has seen is one line.
 */
export const transcriptWindow = (
  messages: ChatMessage[],
  placed: Map<number, PlacedThread[]>,
  visit: ChatVisit | null,
  { isMain, extra }: { isMain: boolean; extra: number }
): TranscriptWindow => {
  const items: Item[] = [];
  const add = (index: number) =>
    placed.get(index)?.forEach(({ kind, thread }) => {
      const at = kind === 'report' ? time(thread.report?.created_at) : time(thread.created_at);
      items.push({ row: { kind, thread }, at, index });
    });
  add(-1);
  messages.forEach((message, index) => {
    items.push({ row: { kind: 'message', index, message }, at: time(message.createdAt), index });
    add(index);
  });
  if (!isMain) return { rows: items.map((item) => item.row), hidden: 0, firstMessageId: messages[0]?.id ?? null, threadIds: new Set() };

  // A settled thread is one line, where it last spoke.
  const lastPlace = new Map<number, number>();
  items.forEach((item, position) => {
    if (item.row.kind !== 'message' && item.row.kind !== 'divider') lastPlace.set(item.row.thread.id, position);
  });
  const shown = items.flatMap((item, position): Item[] => {
    const { row } = item;
    if (row.kind === 'message' || row.kind === 'divider' || !isSettled(row.thread, visit)) return [item];
    if (isNewAt(item.at, visit) && row.kind === 'report') return [item];
    return lastPlace.get(row.thread.id) === position ? [{ ...item, row: { kind: 'line', thread: row.thread } }] : [];
  });

  const isNew = (item: Item) => item.row.kind !== 'card' && item.row.kind !== 'line' && isNewAt(item.at, visit);
  const firstNew = shown.findIndex(isNew);
  const count = shown.filter(
    (item) => isNew(item) && (item.row.kind === 'report' || (item.row.kind === 'message' && item.row.message.role === 'assistant'))
  ).length;
  const hasDivider = firstNew !== -1 && count > 0 && visit?.since != null;

  // The first message of the new part; everything from `start` on is shown.
  const newFrom = hasDivider ? (shown.slice(firstNew).find((item) => item.row.kind === 'message')?.index ?? messages.length) : messages.length;
  const start = Math.max(0, newFrom - (hasDivider ? KEPT_ABOVE_NEW : KEPT_WITHOUT_NEW) - extra);

  const rows: TranscriptRow[] = [];
  const threadIds = new Set<number>();
  shown.forEach((item, position) => {
    if (item.index < start && !(start === 0 && item.index === -1)) return;
    if (hasDivider && position === firstNew && visit?.since != null) rows.push({ kind: 'divider', count, since: visit.since });
    if (item.row.kind !== 'message' && item.row.kind !== 'divider') threadIds.add(item.row.thread.id);
    rows.push(item.row);
  });
  return { rows, hidden: start, firstMessageId: messages[start]?.id ?? null, threadIds };
};

/** The lines above the transcript: finished work whose original is not on the screen below. */
export const linesAbove = (episodes: Episode[], window: TranscriptWindow, hasEarlier: boolean): Episode[] =>
  episodes.filter((episode) => {
    if (episode.thread_id != null) return !window.threadIds.has(episode.thread_id);
    if (window.hidden === 0 && !hasEarlier) return false; // the whole chat is shown: its messages are there
    return window.firstMessageId == null || episode.last_message_id == null || episode.last_message_id < window.firstMessageId;
  });

/** Open threads that wait for the user (a question, or what becomes of a thread whose task was ticked off) and are not on the screen below. */
export const questionsAbove = (threads: ConversationSummary[], window: TranscriptWindow): ConversationSummary[] =>
  threads.filter(
    (thread) =>
      thread.done_at == null &&
      (thread.close_asked === true || (thread.report != null && hasOpenQuestion(thread.report.ui_blocks))) &&
      !window.threadIds.has(thread.id)
  );

/** "since 14:05", "since yesterday", "since Sunday", "since 4 Dec": when the user last looked. */
export const sinceLabel = (since: number, now: number): string => {
  const [then, today] = [new Date(since), new Date(now)];
  const days = Math.round(
    (new Date(today.getFullYear(), today.getMonth(), today.getDate()).getTime() -
      new Date(then.getFullYear(), then.getMonth(), then.getDate()).getTime()) /
      86_400_000
  );
  if (days <= 0) return `since ${then.toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit' })}`;
  if (days === 1) return 'since yesterday';
  if (days < 7) return `since ${then.toLocaleDateString(undefined, { weekday: 'long' })}`;
  return `since ${then.toLocaleDateString(undefined, { day: 'numeric', month: 'short' })}`;
};
