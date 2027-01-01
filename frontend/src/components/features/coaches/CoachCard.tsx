import React, { useState } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { ExternalLink, Pause, Play, RefreshCw } from 'lucide-react';
import { useConfirmDialog } from '../../../hooks/useConfirmDialog';
import { coachesApi, type Coach, type CoachDay } from '../../../lib/coachesApi';
import { formatServerDateTime } from '../../../lib/serverTime';
import { Button } from '../../ui/Button';
import { Card, CardContent, CardHeader } from '../../ui/Card';
import { SyncProblem } from '../SyncProblem';
import { CoachQuestionForm } from './CoachQuestionForm';
import { CoachReviews } from './CoachReviews';
import { CoachSettings } from './CoachSettings';
import { CoachWeekView } from './CoachWeekView';
import { DayReportForm } from './DayReportForm';
import { RunReportForm } from './RunReportForm';
import { WatchPart } from './CoachWatch';
import { coachesQueryKey, useCoachActions, type CoachAction, type CoachActions } from './coachQuestions';
import { dayLabel, daysToGoal, questionTitle } from './coachText';

const goalLine = (coach: Coach): string => {
  const days = daysToGoal(coach);
  const rhythm = coach.source === 'weekly' ? `${coach.weekly_units} × ${coach.unit_amount} ${coach.unit} a week` : null;
  const left = days !== null && days >= 0 ? (days === 0 ? 'today' : `${days} ${days === 1 ? 'day' : 'days'} to go`) : null;
  return [coach.goal, left, rhythm].filter(Boolean).join(' · ');
};

const ownReportLabel = (today: CoachDay | undefined): string => {
  if (today?.watch && !today.effort) return 'Say how it felt';
  return today?.result ? 'Correct today' : 'Report today';
};

/** The report of a day the coach did not ask about, or a correction of an earlier answer. */
const OwnReport: React.FC<{ coach: Coach; actions: CoachActions }> = ({ coach, actions }) => {
  const [isOpen, setIsOpen] = useState(false);
  const today = coach.week?.days.find((day) => day.day === coach.today);
  if (!isOpen) {
    return (
      <Button variant="secondary" onClick={() => setIsOpen(true)}>
        {ownReportLabel(today)}
      </Button>
    );
  }
  const form = {
    coach,
    day: coach.today,
    planned: today?.planned ?? coach.unit_amount,
    isWeek: coach.today === coach.week?.end,
    sleep: coach.watch?.sleep ?? null,
    actions: { ...actions, run: (action: CoachAction) => actions.run(action, { onSuccess: () => setIsOpen(false) }) },
    onCancel: () => setIsOpen(false),
    cancelLabel: 'Cancel',
  };
  return today?.watch ? <RunReportForm {...form} watch={today.watch} /> : <DayReportForm {...form} />;
};

const Sheet: React.FC<{ coach: Coach; actions: CoachActions }> = ({ coach, actions }) => (
  <div className="space-y-2 text-sm">
    {coach.sync_error && (
      <SyncProblem message={coach.sync_error} />
    )}
    <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-gray-500 dark:text-gray-400">
      {coach.sheet_url && (
        <a href={coach.sheet_url} target="_blank" rel="noreferrer" className="inline-flex min-h-11 items-center gap-1.5 font-semibold underline underline-offset-4">
          <ExternalLink size={14} aria-hidden />
          {coach.sheet_title ?? 'Sheet'}, {coach.sheet_tab}
        </a>
      )}
      {coach.synced_at && <span>Read {formatServerDateTime(coach.synced_at, { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' })}</span>}
      <Button
        size="sm"
        variant="ghost"
        icon={<RefreshCw size={14} aria-hidden />}
        isLoading={actions.running?.kind === 'refresh'}
        disabled={Boolean(actions.running)}
        onClick={() => actions.run({ kind: 'refresh' })}
      >
        {coach.sync_error ? 'Try again' : 'Read again'}
      </Button>
    </div>
  </div>
);

/** What the coach asks: today's question, or whether the complaints that hold the plan back are gone. */
const Question: React.FC<{ coach: Coach }> = ({ coach }) => {
  const { question, on_hold_since: since } = coach;
  if (!question && !since) return null;
  return (
    <section aria-label="Question" className="space-y-3">
      <h3 className="text-lg font-bold">
        {questionTitle(question)}
        {question && question.day !== coach.today && <span className="font-normal"> ({dayLabel(question.day)})</span>}
      </h3>
      {!question && since && <p className="text-sm">You reported them on {dayLabel(since)}. Until they are gone, I hold the plan back.</p>}
      <CoachQuestionForm coach={coach} />
    </section>
  );
};

/** One coach: its question first, then the week, the verdict, and everything that rarely changes folded away. */
export const CoachCard: React.FC<{ coach: Coach }> = ({ coach }) => {
  const queryClient = useQueryClient();
  const actions = useCoachActions(coach.id);
  const { confirm, dialog } = useConfirmDialog();
  const remove = useMutation({
    mutationFn: () => coachesApi.remove(coach.id),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: coachesQueryKey }),
  });
  const isPaused = coach.status === 'paused';
  const askDelete = () =>
    confirm({
      title: `Delete ${coach.name}?`,
      message: coach.source === 'sheet' ? 'Its answers and verdicts are deleted. Your sheet stays as it is.' : 'Its answers and verdicts are deleted.',
      confirmLabel: 'Delete coach',
      tone: 'warning',
      onConfirm: () => remove.mutate(),
    });

  return (
    <Card role="region" aria-label={coach.name}>
      <CardHeader>
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="min-w-0">
            <h2 className="break-words text-xl font-bold">{coach.name}</h2>
            <p className="break-words text-sm text-gray-500 dark:text-gray-400">{goalLine(coach)}</p>
          </div>
          <Button
            variant="ghost"
            icon={isPaused ? <Play size={16} aria-hidden /> : <Pause size={16} aria-hidden />}
            disabled={Boolean(actions.running)}
            onClick={() => actions.run({ kind: 'update', values: { status: isPaused ? 'active' : 'paused' } })}
          >
            {isPaused ? 'Go on' : 'Pause'}
          </Button>
        </div>
      </CardHeader>
      <CardContent className="space-y-6">
        {isPaused && <p>Paused. I ask nothing and change nothing.</p>}
        {!isPaused && <Question coach={coach} />}
        {!isPaused && coach.question?.day !== coach.today && coach.can_report_today && <OwnReport coach={coach} actions={actions} />}
        {actions.error && (
          <p role="alert" className="text-sm font-medium text-red-600 dark:text-red-400">
            {actions.error}
          </p>
        )}
        <WatchPart state="offer" coach={coach} actions={actions} />
        <CoachReviews coach={coach} actions={actions} />
        {coach.week ? <CoachWeekView coach={coach} week={coach.week} title="This week" actions={actions} /> : <p>The plan has no entry for this week.</p>}
        {coach.next_week && <CoachWeekView coach={coach} week={coach.next_week} title="Next week" actions={actions} />}
        {coach.source === 'sheet' && <Sheet coach={coach} actions={actions} />}
        <WatchPart state="on" coach={coach} actions={actions} />
        <details>
          <summary className="min-h-11 cursor-pointer content-center font-semibold">Settings and limits</summary>
          <div className="space-y-4 pt-3">
            <WatchPart state="off" coach={coach} actions={actions} />
            <CoachSettings coach={coach} actions={actions} onDelete={askDelete} />
          </div>
        </details>
      </CardContent>
      {dialog}
    </Card>
  );
};
