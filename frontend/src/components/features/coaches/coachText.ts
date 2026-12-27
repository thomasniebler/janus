import { formatServerDate } from '../../../lib/serverTime';
import type { Coach, CoachReview } from '../../../lib/coachesApi';

export const QUESTION_TITLES: Record<NonNullable<Coach['question']>['kind'], string> = {
  unit: 'How did it go today?',
  hold: 'Are the complaints gone?',
  week: 'How was your week?',
};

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
