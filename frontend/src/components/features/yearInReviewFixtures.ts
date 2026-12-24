import type { YearReview, YearReviewTheme, YearWrappedStory } from '../../lib/yearReviewApi';

type Moment = YearReviewTheme['months'][number]['moments'][number];

/** Twelve months; `active` maps a month (1-12) to its count and listed moments. */
const monthsOf = (active: Record<number, [number, Moment[]]>): YearReviewTheme['months'] =>
  Array.from({ length: 12 }, (_, index) => {
    const [count, moments] = active[index + 1] ?? [0, []];
    return { month: index + 1, count, moments };
  });

const moment = (kind: Moment['kind'], date: string, title: string, important = false): Moment => ({
  kind,
  date,
  title,
  important,
});

const renovation: YearReviewTheme = {
  topic_id: 1,
  title: 'House renovation',
  summary: 'New roof and a redesigned garden.',
  status: 'active',
  total: 14,
  mail: 11,
  tasks: 2,
  events: 1,
  subtopics: [
    { topic_id: 2, title: 'Roof', total: 9 },
    { topic_id: 3, title: 'Garden', total: 5 },
  ],
  months: monthsOf({
    3: [9, [moment('mail', '2026-03-02', 'Roof quote', true), moment('task', '2026-03-09', 'Sign the offer')]],
    4: [1, [moment('event', '2026-04-14', 'Roofers on site')]],
    9: [4, [moment('mail', '2026-09-03', 'Garden plan'), moment('task', '2026-09-20', 'Order plants')]],
  }),
};

const conference: YearReviewTheme = {
  topic_id: 4,
  title: 'Conference talk',
  summary: null,
  status: 'resolved',
  total: 3,
  mail: 3,
  tasks: 0,
  events: 0,
  subtopics: [],
  months: monthsOf({ 6: [3, [moment('mail', '2026-06-11', 'Your talk was accepted', true)]] }),
};

const withoutTopic: YearReviewTheme = {
  topic_id: null,
  title: null,
  summary: null,
  status: null,
  total: 1,
  mail: 0,
  tasks: 1,
  events: 0,
  subtopics: [],
  months: monthsOf({ 1: [1, [moment('task', '2026-01-08', 'Renew passport')]] }),
};

export const makeYearReview = (overrides: Partial<YearReview> = {}): YearReview => ({
  year: 2026,
  timezone: 'UTC',
  available_years: [2026, 2025],
  totals: {
    mail: 1240,
    important_mail: 96,
    tasks_done: 3,
    events: 1,
    conversations: 58,
    new_facts: 41,
    new_topics: 3,
  },
  themes: [renovation, conference, withoutTopic],
  ...overrides,
});

/** More themes than the overview lists at first. */
export const manyThemes = (count: number): YearReviewTheme[] =>
  Array.from({ length: count }, (_, index) => ({ ...conference, topic_id: 100 + index, title: `Topic ${index + 1}` }));

export const makeYearWrapped = (overrides: Partial<YearWrappedStory> = {}): YearWrappedStory => ({
  year: 2026,
  model: 'ollama/llama3:latest',
  totals: makeYearReview().totals,
  stats: {
    months: [80, 95, 210, 120, 90, 160, 60, 40, 130, 95, 88, 76],
    busiest_month: 3,
    busiest_day: '2026-03-09',
    busiest_day_count: 31,
    task_weekday: 1,
    task_streak: 6,
  },
  headline: 'The year of the roof',
  opening: 'You started with a leak and ended with a garden.',
  closing: 'May next year stay dry.',
  topics: [
    { topic_id: 1, title: 'House renovation', total: 14, peak_month: 3, line: 'A new roof, and everyone lived to tell.' },
    { topic_id: 4, title: 'Conference talk', total: 3, peak_month: 6, line: 'Accepted, held, applauded.' },
  ],
  error: null,
  ...overrides,
});
