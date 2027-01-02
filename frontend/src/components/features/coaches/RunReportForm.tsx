import React, { useState } from 'react';
import { Check } from 'lucide-react';
import type { Coach, DayReport, WatchDay, WatchSleep } from '../../../lib/coachesApi';
import { Button } from '../../ui/Button';
import { ChoiceRow } from './ChoiceRow';
import type { CoachActions } from './coachQuestions';
import { amount, COMPLAINTS, EFFORTS, runText } from './coachText';
import { WeekQuestions, type WeekAnswers } from './WeekQuestions';

interface RunReportFormProps {
  coach: Coach;
  day: string;
  planned: number | null;
  watch: WatchDay;
  isWeek: boolean;
  sleep: WatchSleep | null;
  actions: CoachActions;
  onCancel: () => void;
  cancelLabel: string;
  isCancelling?: boolean;
}

/** The watch knows how much it was, so only the feeling is left to say. */
export const RunReportForm: React.FC<RunReportFormProps> = ({ coach, day, planned, watch, isWeek, sleep, actions, onCancel, cancelLabel, isCancelling }) => {
  const [effort, setEffort] = useState<NonNullable<DayReport['effort']> | null>(null);
  const [complaints, setComplaints] = useState<'no' | 'yes'>('no');
  const [week, setWeek] = useState<WeekAnswers>({ sleep: null, stress: null });
  const asks = coach.definition;
  const isRunning = Boolean(actions.running);

  const save = (event: React.FormEvent) => {
    event.preventDefault();
    actions.run({
      kind: 'report',
      day,
      report: { effort: effort ?? undefined, complaints: complaints === 'yes', sleep: week.sleep ?? undefined, stress: week.stress ?? undefined },
    });
  };

  return (
    <form onSubmit={save} className="space-y-4">
      <p className="flex items-start gap-2">
        <Check size={18} className="mt-0.5 shrink-0 text-green-500" aria-hidden />
        <span>
          <b>{runText(watch)}</b>
          <span className="block text-sm text-gray-500 dark:text-gray-400">
            {planned === null ? 'Nothing was planned' : `Planned: ${amount(planned)} ${coach.unit}`} · from Polar, {watch.time}
          </span>
        </span>
      </p>
      {asks.asks_effort && <ChoiceRow label="Effort" options={EFFORTS} value={effort} onChange={setEffort} />}
      {asks.asks_complaints && <ChoiceRow label="New complaints?" options={COMPLAINTS} value={complaints} onChange={setComplaints} />}
      {isWeek && <WeekQuestions asks={asks} measured={sleep} value={week} onChange={setWeek} />}
      <div className="flex flex-wrap items-center gap-2.5">
        <Button type="submit" size="lg" disabled={(asks.asks_effort && effort === null) || isRunning} isLoading={actions.running?.kind === 'report'}>
          Save
        </Button>
        <Button type="button" size="lg" variant="ghost" onClick={onCancel} isLoading={isCancelling} disabled={isRunning}>
          {cancelLabel}
        </Button>
        <Button
          type="button"
          size="lg"
          variant="ghost"
          onClick={() => actions.run({ kind: 'refuse', day })}
          isLoading={actions.running?.kind === 'refuse'}
          disabled={isRunning}
        >
          Wrong run
        </Button>
      </div>
      {actions.error && (
        <p role="alert" className="text-sm font-medium text-red-600 dark:text-red-400">
          {actions.error}
        </p>
      )}
    </form>
  );
};
