import { createContext } from 'react';

import { STEP_STATUS_LABELS, type TimelineStep } from '../../lib/planSteps';

/**
 * True inside a view that docks the turn timeline itself (`/chat` in UIv2, JAN-316), so
 * `TurnDetails` leaves out its copy and the timeline is shown once.
 */
export const TurnTimelineDockContext = createContext(false);

/** One line naming where the turn is: the step in progress, or the last one. */
export const summarizeTurn = (steps: TimelineStep[], isChatting: boolean): string => {
  if (steps.length === 0) return isChatting ? 'No steps yet' : 'No steps';
  const current = [...steps].reverse().find((entry) => entry.status !== 'completed' && entry.status !== 'failed') ?? steps[steps.length - 1];
  const count = `${steps.length} ${steps.length === 1 ? 'step' : 'steps'}`;
  return `${count} · step ${current.step.index} ${STEP_STATUS_LABELS[current.status]}`;
};
