import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';

import { historyApi, type TimelineTopic } from '../../../lib/historyApi';
import { parseServerDate } from '../../../lib/serverTime';

export const historySettingsKey = ['history', 'settings'] as const;
export const RANGES = [
  { days: 30, name: '30 days' },
  { days: 90, name: '3 months' },
  { days: 365, name: 'Year' },
] as const;

/** Whether the user switched the history timeline on; false while loading or on error. */
export const useHistoryEnabled = (): boolean =>
  useQuery({ queryKey: historySettingsKey, queryFn: async () => (await historyApi.settings()).data, staleTime: 60_000 }).data?.enabled ?? false;

export const useHistorySettings = () => {
  const queryClient = useQueryClient();
  const query = useQuery({ queryKey: historySettingsKey, queryFn: async () => (await historyApi.settings()).data, staleTime: 60_000 });
  const mutation = useMutation({
    mutationFn: async (enabled: boolean) => (await historyApi.setEnabled(enabled)).data,
    // At once, so the switch and the navigation follow the press; the answer or a failure corrects it.
    onMutate: (enabled) => queryClient.setQueryData(historySettingsKey, { enabled }),
    onSuccess: (data) => {
      queryClient.setQueryData(historySettingsKey, data);
      void queryClient.invalidateQueries({ queryKey: ['history', 'timeline'] });
    },
    onError: () => void queryClient.invalidateQueries({ queryKey: historySettingsKey }),
  });
  return { query, mutation };
};

export const useTimeline = (days: number, enabled: boolean) =>
  useQuery({
    queryKey: ['history', 'timeline', days],
    queryFn: async () => (await historyApi.timeline(days)).data,
    enabled,
  });

export interface TopicFilter {
  /** Show the decisions on the bars and in the list. */
  decisions: boolean;
  openOnly: boolean;
}

export interface Bar {
  topic: TimelineTopic;
  /** Where the bar begins and how wide it is, in percent of the shown range. */
  left: number;
  width: number;
  /** Where each decision sits, in percent of the shown range. */
  marks: { id: number; text: string; at: number }[];
}

export interface Group {
  state: TimelineTopic['state'];
  name: string;
  bars: Bar[];
}

export interface Tick {
  at: number;
  name: string;
}

const GROUP_NAMES: Record<TimelineTopic['state'], string> = {
  open: 'Still open',
  finished: 'Finished, still in memory',
  faded: 'Faded, searchable',
};
/** Narrowest bar, so that a topic of an hour is still seen and pressed. */
const MIN_WIDTH = 1.2;

const time = (value: string | null): number | null => parseServerDate(value)?.getTime() ?? null;
const percent = (moment: number, from: number, to: number) => Math.min(100, Math.max(0, ((moment - from) / (to - from)) * 100));

/** The topics as bars over the last `days` days, grouped by state in the order open, finished, faded. */
export const layoutTimeline = (topics: TimelineTopic[], days: number, now: number, filter: TopicFilter): Group[] => {
  const from = now - days * 86_400_000;
  const bars = topics
    .filter((topic) => !filter.openOnly || topic.state === 'open')
    .map((topic): Bar => {
      const left = percent(time(topic.started_at) ?? now, from, now);
      const right = percent(time(topic.ended_at) ?? now, from, now);
      const width = Math.max(MIN_WIDTH, right - left);
      const marks = filter.decisions
        ? topic.decisions.map((decision) => ({ id: decision.id, text: decision.text, at: percent(time(decision.decided_at) ?? now, from, now) }))
        : [];
      return { topic, left: Math.min(left, 100 - width), width, marks };
    });
  return (['open', 'finished', 'faded'] as const)
    .map((state) => ({ state, name: GROUP_NAMES[state], bars: bars.filter((bar) => bar.topic.state === state) }))
    .filter((group) => group.bars.length > 0);
};

/** A tick at the first of each month of the range (at each week for a month or less). */
export const ticks = (days: number, now: number): Tick[] => {
  const from = now - days * 86_400_000;
  const found: Tick[] = [];
  if (days <= 31) {
    for (let back = Math.floor(days / 7) * 7; back > 0; back -= 7) {
      const moment = now - back * 86_400_000;
      found.push({ at: percent(moment, from, now), name: new Date(moment).toLocaleDateString(undefined, { day: 'numeric', month: 'short' }) });
    }
    return found;
  }
  const first = new Date(from);
  const cursor = new Date(first.getFullYear(), first.getMonth() + 1, 1);
  while (cursor.getTime() < now) {
    found.push({
      at: percent(cursor.getTime(), from, now),
      name: cursor.toLocaleDateString(undefined, days > 200 ? { month: 'short' } : { month: 'long' }),
    });
    cursor.setMonth(cursor.getMonth() + 1);
  }
  return found;
};

/** The topics by the month they ended in, open ones first: the phone's list. */
export const byMonth = (topics: TimelineTopic[], filter: TopicFilter): { name: string; topics: TimelineTopic[] }[] => {
  const groups: { name: string; topics: TimelineTopic[] }[] = [];
  const open = topics.filter((topic) => topic.state === 'open');
  if (open.length > 0) groups.push({ name: 'Still open', topics: open });
  if (filter.openOnly) return groups;
  for (const topic of topics) {
    if (topic.state === 'open') continue;
    const ended = parseServerDate(topic.ended_at);
    const name = ended?.toLocaleDateString(undefined, { month: 'long', year: 'numeric' }) ?? 'Earlier';
    const last = groups[groups.length - 1];
    if (last && last.name === name) last.topics.push(topic);
    else groups.push({ name, topics: [topic] });
  }
  return groups;
};
