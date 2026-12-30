import type { TimelineTopic } from '../../../lib/historyApi';

/** The moment the fixtures count back from. */
export const TIMELINE_NOW = Date.parse('2026-12-30T08:00:00Z');

export const timelineTopic = (overrides: Partial<TimelineTopic>): TimelineTopic => ({
  key: 'thread-1',
  kind: 'thread',
  title: 'Summer trip to Norway',
  result: '',
  started_at: '2026-11-26T09:00:00Z',
  ended_at: null,
  state: 'open',
  thread_id: 1,
  episode_id: null,
  decisions: [
    { id: 1, text: 'Go by train, not by car', decided_at: '2026-11-30T09:00:00Z' },
    { id: 2, text: 'Two weeks from 14 July', decided_at: '2026-12-18T09:00:00Z' },
  ],
  ...overrides,
});

export const timelineTopics: TimelineTopic[] = [
  timelineTopic({}),
  timelineTopic({
    key: 'episode-2',
    title: 'Winter tyres',
    result: 'Fitted on 3 Dec, 412 €',
    started_at: '2026-11-27T09:00:00Z',
    ended_at: '2026-12-03T09:00:00Z',
    state: 'finished',
    thread_id: 2,
    episode_id: 2,
    decisions: [{ id: 3, text: 'Keep the old rims', decided_at: '2026-11-30T09:00:00Z' }],
  }),
  timelineTopic({
    key: 'episode-3',
    kind: 'section',
    title: 'Plumber invoice',
    result: 'Paid 280 € after correction',
    started_at: '2026-11-08T09:00:00Z',
    ended_at: '2026-11-15T09:00:00Z',
    state: 'faded',
    thread_id: null,
    episode_id: 3,
    decisions: [],
  }),
];
