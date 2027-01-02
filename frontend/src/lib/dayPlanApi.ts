import { z } from 'zod';
import api from './httpClient';
import { parseResponse, type Parsed } from './apiValidation';
import { plannerSuggestionListSchema } from './schemas';

const dayPlanSchema = z.looseObject({
  /** The time blocks offered for today; they are listed with the other suggestions. */
  blocks: plannerSuggestionListSchema,
  /** Open tasks that are overdue, due or scheduled today. */
  due: z.number(),
  /** Of those, how many found no free time left today. */
  without_room: z.number(),
});

export type DayPlan = z.infer<typeof dayPlanSchema>;

export const dayPlanApi = {
  /** Offers a time block today for each task that is due, read in the browser's time zone. */
  plan: (): Parsed<DayPlan> =>
    parseResponse(dayPlanSchema)(
      api.post('/api/planner/suggestions/day-plan', { timezone: Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC' })
    ),
};
