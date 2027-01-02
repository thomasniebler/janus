import type { DayPlan } from '../../../lib/dayPlanApi';

const plural = (count: number, one: string, many: string) => `${count} ${count === 1 ? one : many}`;

/** What the plan came to, in one line. */
export const dayPlanLine = (plan: DayPlan): string => {
  if (plan.due === 0) return 'Nothing is due today, so there is nothing to plan.';
  const offered = plan.blocks.length
    ? `I suggest ${plural(plan.blocks.length, 'time block', 'time blocks')} for today. Add or skip each under Suggestions.`
    : 'Everything due today is planned or was skipped.';
  const left = plan.without_room ? ` ${plural(plan.without_room, 'task finds', 'tasks find')} no free time before 18:00.` : '';
  return plan.blocks.length || !plan.without_room ? offered + left : left.trim();
};
