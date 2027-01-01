import { formatServerDate } from '../../../lib/serverTime';
import type { Coach, CoachReview, WatchDay, WatchSleep } from '../../../lib/coachesApi';

const QUESTION_TITLES: Record<NonNullable<Coach['question']>['kind'], string> = {
  unit: 'How did it go today?',
  hold: 'Are the complaints gone?',
  week: 'How was your week?',
};

export const EFFORTS = [['easy', 'Easy'], ['medium', 'Medium'], ['hard', 'Hard']] as const;
export const COMPLAINTS = [['no', 'None'], ['yes', 'Yes, new']] as const;

/** The heading of an open question; after a recorded run only the feeling is left to ask. */
export const questionTitle = (question: Coach['question']): string =>
  question?.kind === 'unit' && question.watch ? 'How did it feel?' : QUESTION_TITLES[question?.kind ?? 'hold'];

export const LIGHTS: Record<CoachReview['light'], { label: string; dot: string }> = {
  green: { label: 'On track', dot: 'bg-green-500' },
  yellow: { label: 'A bit easier', dot: 'bg-amber-400' },
  red: { label: 'Slow down', dot: 'bg-red-500' },
  unknown: { label: 'Nothing reported', dot: 'bg-gray-400' },
};

const REASONS: Record<string, string> = {
  complaints: 'you reported complaints',
  little_done: 'much less was done than planned',
  many_hard: 'many units felt hard',
  tired: 'you slept badly and had a lot of stress',
};

/** 45 → "45", 7.5 → "7.5". */
export const amount = (value: number): string => String(Math.round(value * 10) / 10);

/** "47 min, 6.8 km, pulse 148" */
export const runText = (run: WatchDay): string =>
  [`${run.minutes} min`, run.km && `${amount(run.km)} km`, run.pulse && `pulse ${run.pulse}`].filter(Boolean).join(', ');

/** "7 h 5 min a night, score 78, pulse 52" */
export const sleepText = (sleep: WatchSleep): string =>
  [
    `${Math.floor(sleep.minutes / 60)} h ${sleep.minutes % 60} min a night`,
    sleep.score && `score ${sleep.score}`,
    sleep.pulse && `pulse ${sleep.pulse}`,
  ].filter(Boolean).join(', ');

/** "Tue, Mar 2" in the viewer's locale. */
export const dayLabel = (day: string): string => `${formatServerDate(day, { weekday: 'short', month: 'short', day: 'numeric' })}`;

/** Why the light has its colour, as one sentence, or nothing for a green or empty week. */
export const reasonText = (review: CoachReview): string | null => {
  const reasons = review.reasons.flatMap((reason) => REASONS[reason] ?? []);
  return reasons.length > 0 ? `Because ${reasons.join(' and ')}.` : null;
};

/** What happened to the next week. */
export const cutText = (review: CoachReview): string | null => {
  switch (review.cut_status) {
    case 'done':
      return `I shortened the next week by about ${review.cut_percent} %.`;
    case 'pending':
      return 'I will shorten the next week as soon as Google answers.';
    case 'suggested':
      return `I would shorten the next week by about ${review.cut_percent} %.`;
    default:
      return null;
  }
};

/** Whole days from today to the goal; negative once it is over. */
export const daysToGoal = (coach: Coach): number | null =>
  coach.goal_date === null ? null : Math.round((Date.parse(coach.goal_date) - Date.parse(coach.today)) / 86_400_000);
