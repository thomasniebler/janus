import { z } from 'zod';
import api from './httpClient';
import { parseResponse, type Parsed } from './apiValidation';
import { authUrlSchema } from './opsSchemas';

/** What the watch recorded on one day; `time` is the start on the watch's clock. */
const watchDaySchema = z.looseObject({
  minutes: z.number(),
  km: z.number().nullable().default(null),
  pulse: z.number().nullable().default(null),
  time: z.string(),
});

/** A week's average night; without a `quality` there were too few nights to judge. */
const watchSleepSchema = z.looseObject({
  nights: z.number(),
  minutes: z.number(),
  score: z.number().nullable().default(null),
  pulse: z.number().nullable().default(null),
  quality: z.enum(['good', 'medium', 'bad']).nullable().default(null),
});

const watchSchema = z.looseObject({
  state: z.enum(['offer', 'off', 'on']),
  connected: z.boolean(),
  sports: z.array(z.enum(['running', 'trail_running', 'walking', 'cycling', 'swimming', 'strength', 'other'])),
  last_run_day: z.string().nullable().default(null),
  last_run_time: z.string().nullable().default(null),
  sync_error: z.string().nullable().default(null),
  sleep: watchSleepSchema.nullable().default(null),
});

const daySchema = z.looseObject({
  day: z.string(),
  planned: z.number().nullable().default(null),
  planned_before: z.number().nullable().default(null),
  text: z.string().nullable().default(null),
  result: z.enum(['as_planned', 'shorter', 'dropped']).nullable().default(null),
  actual: z.number().nullable().default(null),
  effort: z.enum(['easy', 'medium', 'hard']).nullable().default(null),
  complaints: z.boolean().default(false),
  watch: watchDaySchema.nullable().default(null),
});

const weekSchema = z.looseObject({
  start: z.string(),
  end: z.string(),
  phase: z.string().nullable().default(null),
  note: z.string().nullable().default(null),
  days: z.array(daySchema),
  planned: z.number(),
  actual: z.number(),
  units_planned: z.number(),
  units_done: z.number(),
});

const reviewSchema = z.looseObject({
  id: z.number(),
  week_start: z.string(),
  light: z.enum(['green', 'yellow', 'red', 'unknown']),
  reasons: z.array(z.string()),
  planned: z.number(),
  actual: z.number(),
  units_planned: z.number(),
  units_done: z.number(),
  cut_percent: z.number(),
  cut_status: z.enum(['none', 'suggested', 'pending', 'done']),
});

const changeSchema = z.looseObject({
  id: z.number(),
  week_start: z.string(),
  day: z.string().nullable().default(null),
  old: z.number().nullable().default(null),
  new: z.number().nullable().default(null),
  status: z.enum(['applied', 'undone', 'overruled']),
  can_undo: z.boolean(),
});

const rulesSchema = z.looseObject({
  min_done_percent: z.number(),
  max_hard: z.number(),
  yellow_cut: z.number(),
  red_cut: z.number(),
});

/** What this kind of coach asks and may change; a server that does not say is a training coach. */
const TRAINING_KIND = { kind: 'training', label: 'Training', asks_effort: true, asks_complaints: true, asks_sleep: true, asks_stress: true, can_shorten: true };
const kindSchema = z.looseObject({
  kind: z.string(),
  label: z.string(),
  asks_effort: z.boolean(),
  asks_complaints: z.boolean(),
  asks_sleep: z.boolean(),
  asks_stress: z.boolean(),
  can_shorten: z.boolean(),
});

const coachSchema = z.looseObject({
  id: z.number(),
  definition: kindSchema.default(TRAINING_KIND),
  name: z.string(),
  goal: z.string().nullable().default(null),
  goal_date: z.string().nullable().default(null),
  status: z.enum(['active', 'paused']),
  source: z.enum(['sheet', 'weekly']),
  unit: z.string(),
  weekly_units: z.number().nullable().default(null),
  unit_amount: z.number().nullable().default(null),
  sheet_title: z.string().nullable().default(null),
  sheet_tab: z.string().nullable().default(null),
  sheet_url: z.string().nullable().default(null),
  writes_reports: z.boolean(),
  ask_at: z.string(),
  may_shorten: z.boolean(),
  rules: rulesSchema,
  on_hold_since: z.string().nullable().default(null),
  synced_at: z.string().nullable().default(null),
  sync_error: z.string().nullable().default(null),
  today: z.string(),
  question: z
    .looseObject({
      id: z.number(),
      day: z.string(),
      kind: z.enum(['unit', 'hold', 'week']),
      planned: z.number().nullable().default(null),
      watch: watchDaySchema.nullable().default(null),
      sleep: watchSleepSchema.nullable().default(null),
    })
    .nullable()
    .default(null),
  can_report_today: z.boolean(),
  week: weekSchema.nullable().default(null),
  next_week: weekSchema.nullable().default(null),
  reviews: z.array(reviewSchema),
  changes: z.array(changeSchema),
  watch: watchSchema.nullable().default(null),
});

const overviewSchema = z.looseObject({ coaches: z.array(coachSchema), google_connected: z.boolean(), drive_allowed: z.boolean() });

const columnsSchema = z.looseObject({
  header_row: z.number(),
  week: z.string(),
  days: z.array(z.string()),
  actual: z.string().nullable().default(null),
  feedback: z.string().nullable().default(null),
  note: z.string().nullable().default(null),
  phase: z.string().nullable().default(null),
});

const sheetPreviewSchema = z.looseObject({
  id: z.string(),
  title: z.string(),
  tabs: z.array(z.string()),
  tab: z.string().nullable().default(null),
  columns: columnsSchema.nullable().default(null),
  labels: z.record(z.string(), z.string()),
  weeks: z.number(),
  first_week: z.string().nullable().default(null),
  last_week: z.string().nullable().default(null),
  sample: z.array(z.looseObject({ day: z.string(), amount: z.number() })).default([]),
  error: z.string().nullable().default(null),
});

const sheetFilesSchema = z.array(z.looseObject({ id: z.string(), name: z.string(), modified_at: z.string().nullable().default(null) }));

export type Coach = z.infer<typeof coachSchema>;
export type CoachDay = z.infer<typeof daySchema>;
export type CoachWeek = z.infer<typeof weekSchema>;
export type CoachReview = z.infer<typeof reviewSchema>;
export type CoachChange = z.infer<typeof changeSchema>;
export type CoachWatch = z.infer<typeof watchSchema>;
export type Sport = CoachWatch['sports'][number];
export type WatchDay = z.infer<typeof watchDaySchema>;
export type WatchSleep = z.infer<typeof watchSleepSchema>;
export type CoachOverview = z.infer<typeof overviewSchema>;
export type SheetColumns = z.infer<typeof columnsSchema>;
export type SheetPreview = z.infer<typeof sheetPreviewSchema>;
export type SheetFile = z.infer<typeof sheetFilesSchema>[number];

/** How a day went; `result` is left out when the watch filled it in, or when only the weekly questions are answered. */
export interface DayReport {
  result?: 'as_planned' | 'shorter' | 'dropped';
  actual?: number;
  effort?: 'easy' | 'medium' | 'hard';
  complaints?: boolean;
  sleep?: 'good' | 'medium' | 'bad';
  stress?: 'low' | 'medium' | 'high';
}

export interface CoachCreate {
  name: string;
  goal?: string;
  goal_date?: string;
  source: 'sheet' | 'weekly';
  unit: string;
  weekly_units?: number;
  unit_amount?: number;
  sheet_id?: string;
  sheet_title?: string;
  sheet_tab?: string;
  sheet_columns?: SheetColumns;
  timezone: string;
  ask_at: string;
  may_shorten: boolean;
}

export type CoachUpdate = Partial<
  Pick<Coach, 'name' | 'goal' | 'goal_date' | 'status' | 'weekly_units' | 'unit_amount' | 'ask_at' | 'may_shorten' | 'rules'>
>;

const parseCoach = parseResponse(coachSchema);

/** Coaches. Every change answers with the coach as it is afterwards. */
export const coachesApi = {
  list: (): Parsed<CoachOverview> => parseResponse(overviewSchema)(api.get('/api/coaches')),
  create: (body: CoachCreate): Parsed<Coach> => parseCoach(api.post('/api/coaches', body)),
  update: (id: number, body: CoachUpdate): Parsed<Coach> => parseCoach(api.patch(`/api/coaches/${id}`, body)),
  remove: (id: number) => api.delete(`/api/coaches/${id}`),
  refresh: (id: number): Parsed<Coach> => parseCoach(api.post(`/api/coaches/${id}/refresh`)),
  report: (id: number, day: string, body: DayReport): Parsed<Coach> => parseCoach(api.put(`/api/coaches/${id}/days/${day}`, body)),
  skip: (id: number): Parsed<Coach> => parseCoach(api.post(`/api/coaches/${id}/skip`)),
  answerHold: (id: number, gone: boolean, fullPlan: boolean): Parsed<Coach> =>
    parseCoach(api.post(`/api/coaches/${id}/hold`, { gone, full_plan: fullPlan })),
  applyReview: (id: number, reviewId: number): Parsed<Coach> => parseCoach(api.post(`/api/coaches/${id}/reviews/${reviewId}/apply`)),
  undo: (id: number, changeId: number): Parsed<Coach> => parseCoach(api.post(`/api/coaches/${id}/changes/${changeId}/undo`)),
  /** "Wrong run": what the watch recorded that day does not count. */
  refuseRun: (id: number, day: string): Parsed<Coach> => parseCoach(api.post(`/api/coaches/${id}/days/${day}/wrong-run`)),
  /** The sports taken from the watch; none stops using it. */
  chooseWatch: (id: number, sports: Sport[]): Parsed<Coach> => parseCoach(api.put(`/api/coaches/${id}/watch`, { sports })),
  /** Polar's consent screen; it comes back to `/coaches?polar=...`. */
  polarAuthUrl: (id: number): Parsed<{ url: string }> => parseResponse(authUrlSchema)(api.get('/api/polar/auth-url', { params: { coach_id: id } })),
  searchSheets: (q: string): Parsed<SheetFile[]> => parseResponse(sheetFilesSchema)(api.get('/api/coaches/sheets', { params: { q } })),
  previewSheet: (file: string, tab?: string): Parsed<SheetPreview> =>
    parseResponse(sheetPreviewSchema)(api.get('/api/coaches/sheets/preview', { params: { file, tab } })),
};
