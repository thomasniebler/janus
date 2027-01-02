import React, { useState } from 'react';
import type { Coach, DayReport, WatchSleep } from '../../../lib/coachesApi';
import { Button } from '../../ui/Button';
import { Input } from '../../ui/Input';
import { ChoiceRow } from './ChoiceRow';
import type { CoachActions } from './coachQuestions';
import { amount, COMPLAINTS, EFFORTS } from './coachText';
import { WeekQuestions, type WeekAnswers } from './WeekQuestions';

interface DayReportFormProps {
  coach: Coach;
  day: string;
  planned: number | null;
  /** Also ask about sleep and stress, once a week. */
  isWeek: boolean;
  /** The nights the watch recorded, for the weekly questions. */
  sleep: WatchSleep | null;
  actions: CoachActions;
  /** The way out: skip a question, or close a form the user opened. */
  onCancel: () => void;
  cancelLabel: string;
  isCancelling?: boolean;
}

const RESULTS = [['as_planned', 'As planned'], ['shorter', 'Shorter'], ['dropped', 'Not done']] as const;
const EXTRA_RESULTS = [['as_planned', 'Done']] as const;

/** A shorter unit starts at three quarters of the plan, so that often one tap is enough. */
const suggestedAmount = (planned: number | null) => (planned ? amount(Math.floor((planned * 0.75) / 5) * 5 || planned / 2) : '');

type Result = NonNullable<DayReport['result']>;

const ResultRow: React.FC<{ planned: number | null; unit: string; value: Result | null; onChange: (value: Result) => void }> = ({ planned, unit, ...choice }) =>
  planned === null ? (
    <ChoiceRow label="Nothing was planned" options={EXTRA_RESULTS} {...choice} />
  ) : (
    <ChoiceRow label={`Planned: ${amount(planned)} ${unit}`} options={RESULTS} {...choice} />
  );

const SaveError: React.FC<{ message: string | null }> = ({ message }) =>
  message && (
    <p role="alert" className="text-sm font-medium text-red-600 dark:text-red-400">
      {message}
    </p>
  );

/** A question only the coaches ask whose definition names it. */
const Asked: React.FC<{ when: boolean; children: React.ReactNode }> = ({ when, children }) => (when ? <>{children}</> : null);

const asksOfTheWeek = (isWeek: boolean, asks: Coach['definition']) => isWeek && (asks.asks_sleep || asks.asks_stress);

/** A coach with no weekly questions closes its week with a plain Save. */
const weekIsComplete = (asksWeek: boolean, week: WeekAnswers) => !asksWeek || Boolean(week.sleep ?? week.stress);

/** Reports one day with a few taps. Nothing here asks a model. */
export const DayReportForm: React.FC<DayReportFormProps> = ({ coach, day, planned, isWeek, sleep, actions, onCancel, cancelLabel, isCancelling }) => {
  const [result, setResult] = useState<Result | null>(null);
  const [actual, setActual] = useState(suggestedAmount(planned));
  const [effort, setEffort] = useState<NonNullable<DayReport['effort']> | null>(null);
  const [complaints, setComplaints] = useState<'no' | 'yes'>('no');
  const [week, setWeek] = useState<WeekAnswers>({ sleep: null, stress: null });

  const asksUnit = planned !== null || !isWeek;
  const needsAmount = result === 'shorter' || (result === 'as_planned' && planned === null);
  const typed = Number(actual.replace(',', '.'));
  // `typed` is 0 for an empty field and NaN for anything that is not a number.
  const unitIsComplete = result !== null && (!needsAmount || typed > 0);
  const asks = coach.definition;
  const asksWeek = asksOfTheWeek(isWeek, asks);
  const canSave = asksUnit ? unitIsComplete : weekIsComplete(asksWeek, week);
  const isSaving = actions.running?.kind === 'report';
  const wasDone = result !== null && result !== 'dropped';

  const save = (event: React.FormEvent) => {
    event.preventDefault();
    actions.run({
      kind: 'report',
      day,
      report: {
        result: result ?? undefined,
        actual: needsAmount ? typed : undefined,
        effort: (wasDone && effort) || undefined,
        complaints: complaints === 'yes',
        sleep: week.sleep ?? undefined,
        stress: week.stress ?? undefined,
      },
    });
  };

  return (
    <form onSubmit={save} className="space-y-4">
      {asksUnit && (
        <>
          <ResultRow planned={planned} unit={coach.unit} value={result} onChange={setResult} />
          {needsAmount && (
            <div className="max-w-40">
              <Input label={`How much (${coach.unit})`} inputMode="decimal" value={actual} onChange={(event) => setActual(event.target.value)} />
            </div>
          )}
          {wasDone && <Asked when={asks.asks_effort}><ChoiceRow label="How did it feel?" options={EFFORTS} value={effort} onChange={setEffort} /></Asked>}
          {result !== null && <Asked when={asks.asks_complaints}><ChoiceRow label="New complaints?" options={COMPLAINTS} value={complaints} onChange={setComplaints} /></Asked>}
        </>
      )}
      {asksWeek && <WeekQuestions asks={asks} measured={sleep} value={week} onChange={setWeek} />}
      <div className="flex flex-wrap items-center gap-2.5">
        <Button type="submit" size="lg" disabled={!canSave} isLoading={isSaving}>
          Save
        </Button>
        <Button type="button" size="lg" variant="ghost" onClick={onCancel} isLoading={isCancelling} disabled={isSaving}>
          {cancelLabel}
        </Button>
      </div>
      <SaveError message={actions.error} />
    </form>
  );
};
