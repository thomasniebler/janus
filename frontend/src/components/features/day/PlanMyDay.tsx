import React from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { CalendarClock } from 'lucide-react';

import { dayPlanApi } from '../../../lib/dayPlanApi';
import { dayPlanLine } from './dayPlanLine';
import { Button } from '../../ui/Button';
import { PLAN_QUERY_KEYS } from './dayQueries';

/**
 * Asks Janus for time blocks for what is due today. The blocks arrive as suggestions: nothing enters the calendar
 * until the user adds it.
 */
export const PlanMyDay: React.FC = () => {
  const queryClient = useQueryClient();
  const plan = useMutation({
    mutationFn: async () => (await dayPlanApi.plan()).data,
    onSuccess: () => Promise.all(PLAN_QUERY_KEYS.map((queryKey) => queryClient.invalidateQueries({ queryKey }))),
  });
  return (
    <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
      <Button variant="secondary" size="sm" disabled={plan.isPending} onClick={() => plan.mutate()}>
        <CalendarClock size={16} aria-hidden="true" className="mr-1.5" />
        Plan my day
      </Button>
      {plan.data && <p role="status" className="text-sm text-gray-600 dark:text-gray-300">{dayPlanLine(plan.data)}</p>}
      {plan.isError && <p role="alert" className="text-sm text-red-600 dark:text-red-400">The day could not be planned. Please try again.</p>}
    </div>
  );
};
