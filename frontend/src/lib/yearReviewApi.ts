import { z } from 'zod';
import api from './httpClient';
import { parseResponse, type Parsed } from './apiValidation';

const count = z.number().int().nonnegative();

const yearReviewThemeSchema = z.looseObject({
  topic_id: z.number().int().nullable(),
  title: z.string().nullable(),
  summary: z.string().nullable(),
  status: z.string().nullable(),
  total: count,
  mail: count,
  tasks: count,
  events: count,
  subtopics: z.array(z.looseObject({ topic_id: z.number().int(), title: z.string(), total: count })),
  months: z
    .array(
      z.looseObject({
        month: z.number().int().min(1).max(12),
        count,
        moments: z.array(
          z.looseObject({
            kind: z.enum(['mail', 'task', 'event']),
            date: z.string(),
            title: z.string(),
            important: z.boolean(),
          })
        ),
      })
    )
    .length(12),
});

const totalsSchema = z.looseObject({
  mail: count,
  important_mail: count,
  tasks_done: count,
  events: count,
  conversations: count,
  new_facts: count,
  new_topics: count,
});

const yearReviewSchema = z.looseObject({
  year: z.number().int(),
  timezone: z.string(),
  available_years: z.array(z.number().int()),
  totals: totalsSchema,
  themes: z.array(yearReviewThemeSchema),
});

const month = z.number().int().min(1).max(12);

const yearWrappedSchema = z.looseObject({
  year: z.number().int(),
  model: z.string(),
  totals: totalsSchema,
  stats: z.looseObject({
    months: z.array(count).length(12),
    busiest_month: month.nullable(),
    busiest_day: z.string().nullable(),
    busiest_day_count: count,
    task_weekday: z.number().int().min(1).max(7).nullable(),
    task_streak: count,
  }),
  headline: z.string().nullable(),
  opening: z.string().nullable(),
  closing: z.string().nullable(),
  topics: z.array(
    z.looseObject({
      topic_id: z.number().int(),
      title: z.string(),
      total: count,
      peak_month: month,
      line: z.string().nullable(),
    })
  ),
  error: z.string().nullable(),
});

export type YearWrappedStory = z.infer<typeof yearWrappedSchema>;
export type YearReviewTheme = z.infer<typeof yearReviewThemeSchema>;
export type YearReview = z.infer<typeof yearReviewSchema>;

export const yearReviewApi = {
  /** The signed-in user's year grouped by topic; the current year when `year` is omitted. */
  get: (year: number | undefined, timezone: string): Parsed<YearReview> =>
    parseResponse(yearReviewSchema)(api.get('/api/year-review', { params: { year, timezone } })),
  /** Counts the year and has the chat model write about it; sends it topic names and mail subjects. */
  wrap: (year: number, timezone: string): Parsed<YearWrappedStory> =>
    parseResponse(yearWrappedSchema)(api.post('/api/year-review/wrapped', { year, timezone })),
};
