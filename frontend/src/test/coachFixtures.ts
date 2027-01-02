import type { CoachActions } from '../components/features/coaches/coachQuestions';
import type { Coach, CoachOverview, CoachReview, CoachWeek, SheetFile, SheetPreview, WatchSleep } from '../lib/coachesApi';

/** No button pressed yet. */
export const idleActions: CoachActions = { run: () => {}, running: undefined, done: undefined, error: null };

/** Invented plans for stories and tests; "today" is Thursday, March 4, 2027. */
const day = (date: string, planned: number | null, more: Partial<CoachWeek['days'][number]> = {}): CoachWeek['days'][number] => ({
  day: date, planned, planned_before: null, text: null, result: null, actual: null, effort: null, complaints: false, watch: null, ...more,
});

export const thisWeek: CoachWeek = {
  start: '2027-03-01', end: '2027-03-07', phase: 'Base', note: 'Easy running, one longer run',
  days: [day('2027-03-02', 40, { result: 'as_planned', actual: 40, effort: 'medium' }), day('2027-03-04', 45, { text: '45 hills' }), day('2027-03-07', 80)],
  planned: 165, actual: 40, units_planned: 3, units_done: 1,
};

export const nextWeek: CoachWeek = {
  start: '2027-03-08', end: '2027-03-14', phase: 'Base', note: null,
  days: [day('2027-03-09', 40), day('2027-03-11', 45), day('2027-03-14', 90)],
  planned: 175, actual: 0, units_planned: 3, units_done: 0,
};

export const review: CoachReview = {
  id: 5, week_start: '2027-02-22', light: 'green', reasons: [], planned: 150, actual: 140, units_planned: 3, units_done: 3, cut_percent: 0, cut_status: 'none',
};

/** What a training coach asks and may change. */
export const trainingKind: Coach['definition'] = {
  kind: 'training', label: 'Training', asks_effort: true, asks_complaints: true, asks_sleep: true, asks_stress: true, can_shorten: true,
};

export const runningCoach: Coach = {
  definition: trainingKind,
  id: 1, name: 'Running', goal: 'Finish a 20 km run', goal_date: '2027-05-16', status: 'active', source: 'sheet', unit: 'min',
  weekly_units: null, unit_amount: null, sheet_title: 'Running 2027', sheet_tab: 'Year', sheet_url: 'https://docs.google.com/spreadsheets/d/example', writes_reports: true,
  ask_at: '19:30', may_shorten: true, rules: { min_done_percent: 70, max_hard: 2, yellow_cut: 20, red_cut: 50 },
  on_hold_since: null, synced_at: '2027-03-04T18:30:00Z', sync_error: null, today: '2027-03-04',
  question: { id: 11, day: '2027-03-04', kind: 'unit', planned: 45, watch: null, sleep: null }, can_report_today: true,
  week: thisWeek, next_week: nextWeek, reviews: [review], changes: [], watch: null,
};

/** After a yellow week: two days of the next one are shortened. */
export const shortenedCoach: Coach = {
  ...runningCoach,
  question: null,
  next_week: {
    ...nextWeek, planned: 145,
    days: [day('2027-03-09', 30, { planned_before: 40 }), day('2027-03-11', 45, { text: '45 hills' }), day('2027-03-14', 70, { planned_before: 90 })],
  },
  reviews: [{ ...review, id: 6, light: 'yellow', reasons: ['little_done'], actual: 80, units_done: 2, cut_percent: 20, cut_status: 'done' }, review],
  changes: [
    { id: 21, week_start: '2027-03-08', day: '2027-03-09', old: 40, new: 30, status: 'applied', can_undo: true },
    { id: 22, week_start: '2027-03-08', day: '2027-03-14', old: 90, new: 70, status: 'applied', can_undo: true },
  ],
};

export const measuredSleep: WatchSleep = { nights: 5, minutes: 425, score: 78, pulse: 52, quality: 'good' };

/** With a Polar watch: Tuesday's run is in, and today's is waiting for how it felt. */
export const watchCoach: Coach = {
  ...runningCoach,
  question: { id: 13, day: '2027-03-04', kind: 'unit', planned: 45, watch: { minutes: 47, km: 6.8, pulse: 148, time: '18:12' }, sleep: null },
  week: {
    ...thisWeek, actual: 89, units_done: 2,
    days: [
      day('2027-03-02', 40, { result: 'as_planned', actual: 42, effort: 'medium', watch: { minutes: 42, km: 6.1, pulse: 144, time: '18:05' } }),
      day('2027-03-04', 45, { result: 'as_planned', actual: 47, watch: { minutes: 47, km: 6.8, pulse: 148, time: '18:12' } }),
      day('2027-03-07', 80),
    ],
  },
  watch: { state: 'on', connected: true, sports: ['running', 'trail_running'], last_run_day: '2027-03-04', last_run_time: '18:12', sync_error: null, sleep: measuredSleep },
};

/** Before the owner has said whether they use a watch. */
export const offeredCoach: Coach = {
  ...runningCoach,
  question: null,
  watch: { state: 'offer', connected: false, sports: [], last_run_day: null, last_run_time: null, sync_error: null, sleep: null },
};

/** A coach without a sheet: a number of units a week. */
export const guitarCoach: Coach = {
  ...runningCoach,
  id: 2, name: 'Guitar', goal: 'Play three songs', goal_date: null, source: 'weekly', weekly_units: 3, unit_amount: 20,
  sheet_title: null, sheet_tab: null, sheet_url: null, writes_reports: false, synced_at: null, question: null,
  week: { ...thisWeek, phase: null, note: null, days: [day('2027-03-02', 20, { result: 'as_planned', actual: 20 })], planned: 60, actual: 20 },
  next_week: { ...nextWeek, phase: null, days: [], planned: 40, units_planned: 2 },
  reviews: [], changes: [{ id: 31, week_start: '2027-03-08', day: null, old: 3, new: 2, status: 'applied', can_undo: true }],
};

/** A second kind of coach: it asks only whether the unit was done, and never shortens. */
export const practiceCoach: Coach = {
  ...guitarCoach,
  id: 3, name: 'Piano', changes: [],
  definition: { kind: 'practice', label: 'Practice', asks_effort: false, asks_complaints: false, asks_sleep: false, asks_stress: false, can_shorten: false },
  question: { id: 14, day: '2027-03-04', kind: 'unit', planned: 20, watch: null, sleep: null },
};

export const coachOverview: CoachOverview = { coaches: [runningCoach, guitarCoach], google_connected: true, drive_allowed: true };

export const sheetPreview: SheetPreview = {
  id: 'example', title: 'Running 2027', tabs: ['Rules', 'Year'], tab: 'Year', weeks: 53, error: null,
  first_week: '2026-12-28', last_week: '2027-12-27',
  sample: [{ day: '2027-03-02', amount: 40 }, { day: '2027-03-04', amount: 45 }, { day: '2027-03-07', amount: 80 }],
  columns: { header_row: 3, week: 'B', days: ['E', 'F', 'G', 'H', 'I', 'J', 'K'], actual: 'N', feedback: 'P', note: 'M', phase: 'D' },
  labels: { A: 'KW', B: 'Von', D: 'Phase', E: 'Mo', F: 'Di', G: 'Mi', H: 'Do', I: 'Fr', J: 'Sa', K: 'So', M: 'Focus', N: 'Actual (min)', P: 'Feedback' },
};

/** A sheet, or a tab, without a plan. */
export const emptyPreview: SheetPreview = {
  ...sheetPreview, id: 'budget', title: 'Household budget', tab: 'Rules', columns: null, labels: {}, weeks: 0, first_week: null, last_week: null, sample: [],
  error: 'This tab needs one header row that names all seven weekdays, and a column with the first day of each week.',
};

export const sheetFiles: SheetFile[] = [
  { id: 'example', name: 'Running 2027', modified_at: '2027-03-03T18:00:00Z' },
  { id: 'budget', name: 'Household budget', modified_at: '2027-02-20T09:00:00Z' },
];
