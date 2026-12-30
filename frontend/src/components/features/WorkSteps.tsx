import React from 'react';
import { CheckCircle2, Circle, CircleDot, Loader2 } from 'lucide-react';

import type { ConversationSummary, WorkSteps } from '../../types';

type StepState = 'done' | 'working' | 'next' | 'open';

const ICONS: Record<StepState, React.ReactNode> = {
  done: <CheckCircle2 size={13} className="text-emerald-600 dark:text-emerald-400" aria-hidden="true" />,
  working: <Loader2 size={13} className="animate-spin text-primary uiv2:text-v2-accent uiv3:text-v3-accent" aria-hidden="true" />,
  next: <CircleDot size={13} className="text-gray-500 dark:text-gray-400" aria-hidden="true" />,
  open: <Circle size={13} className="text-gray-400" aria-hidden="true" />,
};

const SPOKEN: Record<StepState, string> = { done: 'done', working: 'in progress', next: 'next', open: 'open' };

const stateOf = (work: WorkSteps, index: number, isRunning: boolean): StepState => {
  if (index < work.done) return 'done';
  if (index > work.done) return 'open';
  return isRunning ? 'working' : 'next';
};

/** Where the work stands in a few words: the current step while there is one, else that all are done. */
const progressLabel = ({ steps, done }: WorkSteps): string =>
  done < steps.length ? `Step ${done + 1} of ${steps.length}: ${steps[done]}` : `All ${steps.length} steps done`;

/** Spans only, so that it may stand inside a card that is a button. */
const StepRows: React.FC<{ work: WorkSteps; isRunning: boolean }> = ({ work, isRunning }) => (
  <span role="list" aria-label="Steps" className="block space-y-1">
    {work.steps.map((step, index) => {
      const state = stateOf(work, index, isRunning);
      return (
        <span key={`${index}-${step}`} role="listitem" data-state={state} className="flex items-start gap-1.5 text-xs">
          <span className="mt-0.5 shrink-0">{ICONS[state]}</span>
          <span
            className={
              state === 'done'
                ? 'text-gray-500 line-through decoration-gray-300 dark:text-gray-400 dark:decoration-gray-600'
                : `text-gray-700 dark:text-gray-200 ${state === 'working' ? 'font-semibold' : ''}`
            }
          >
            {step}
            <span className="sr-only">, {SPOKEN[state]}</span>
          </span>
        </span>
      );
    })}
  </span>
);

/** On a thread's card: the approach and every step while there is work left, one line once there is none. */
export const WorkStepsPreview: React.FC<{ thread: ConversationSummary }> = ({ thread }) => {
  const work = thread.work_steps;
  if (!work || thread.state === 'done') return null;
  if (work.done >= work.steps.length) {
    return <span className="mt-0.5 block text-[11px] text-gray-500 dark:text-gray-400">{progressLabel(work)}</span>;
  }
  return (
    <span className="mt-1.5 block space-y-1.5" data-testid="work-steps">
      <span className="line-clamp-2 text-xs text-gray-600 dark:text-gray-300">{work.approach}</span>
      <StepRows work={work} isRunning={thread.state === 'running'} />
    </span>
  );
};

/** In the head of an open thread: one line with the current step, which unfolds to the approach and all steps. */
export const WorkStepsFold: React.FC<{ thread: ConversationSummary }> = ({ thread }) => {
  const work = thread.work_steps;
  if (!work) return null;
  return (
    <details className="mt-1.5 text-xs text-gray-600 dark:text-gray-300" data-testid="work-steps">
      <summary className="cursor-pointer select-none truncate font-medium">{progressLabel(work)}</summary>
      <div className="mt-1.5 max-h-48 space-y-1.5 overflow-y-auto">
        <p>{work.approach}</p>
        <StepRows work={work} isRunning={thread.state === 'running'} />
      </div>
    </details>
  );
};
