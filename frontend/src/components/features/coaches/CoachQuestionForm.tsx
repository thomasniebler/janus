import React from 'react';
import type { Coach } from '../../../lib/coachesApi';
import { Button } from '../../ui/Button';
import { useCoachActions } from './coachQuestions';
import { DayReportForm } from './DayReportForm';
import { RunReportForm } from './RunReportForm';

/** The complaints question: every answer is one tap, and "gone" says at once how to go on. */
const HoldAnswers: React.FC<{ actions: ReturnType<typeof useCoachActions>; onSkip?: () => void }> = ({ actions, onSkip }) => {
  const running = actions.running;
  const isRunning = (gone: boolean, fullPlan: boolean) => running?.kind === 'hold' && running.gone === gone && running.fullPlan === fullPlan;
  const hold = (gone: boolean, fullPlan: boolean) => ({
    onClick: () => actions.run({ kind: 'hold', gone, fullPlan }),
    isLoading: isRunning(gone, fullPlan),
    disabled: Boolean(running),
  });
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap gap-2.5">
        <Button size="lg" {...hold(true, true)}>Gone, back to the full plan</Button>
        <Button size="lg" variant="secondary" {...hold(true, false)}>Gone, but keep it short</Button>
        <Button size="lg" variant="secondary" {...hold(false, false)}>Not yet</Button>
        {onSkip && (
          <Button size="lg" variant="ghost" onClick={onSkip} disabled={Boolean(running)} isLoading={running?.kind === 'skip'}>
            Skip
          </Button>
        )}
      </div>
      <p className="text-sm">I cannot judge complaints. If they stay or get worse, please see a doctor.</p>
      {actions.error && <p role="alert" className="text-sm font-medium text-red-600 dark:text-red-400">{actions.error}</p>}
    </div>
  );
};

/** The answer to a coach's open question, on its page and on the owl's home page. */
export const CoachQuestionForm: React.FC<{ coach: Coach }> = ({ coach }) => {
  const actions = useCoachActions(coach.id);
  const question = coach.question;
  if (!question && !coach.on_hold_since) return null;
  const skip = () => actions.run({ kind: 'skip' });
  if (!question || question.kind === 'hold') return <HoldAnswers actions={actions} onSkip={question ? skip : undefined} />;
  const form = {
    coach,
    day: question.day,
    planned: question.planned,
    isWeek: question.kind === 'week',
    sleep: question.sleep,
    actions,
    onCancel: skip,
    cancelLabel: 'Skip',
    isCancelling: actions.running?.kind === 'skip',
  };
  return question.watch ? <RunReportForm key={question.id} {...form} watch={question.watch} /> : <DayReportForm key={question.id} {...form} />;
};
