import React, { useState } from 'react';
import type { Coach, DayReport } from '../../../lib/coachesApi';
import { Button } from '../../ui/Button';
import { Input } from '../../ui/Input';
import { ChoiceRow } from './ChoiceRow';
import type { CoachActions } from './coachQuestions';
import { amount } from './coachText';

interface DayReportFormProps {
  coach: Coach;
  day: string;
  planned: number | null;
  /** Also ask about sleep and stress, once a week. */
  isWeek: boolean;
  actions: CoachActions;
  /** The way out: skip a question, or close a form the user opened. */
  onCancel: () => void;
  cancelLabel: string;
  isCancelling?: boolean;
}

const RESULTS = [['as_planned', 'As planned'], ['shorter', 'Shorter'], ['dropped', 'Not done']] as const;
const EXTRA_RESULTS = [['as_planned', 'Done']] as const;
const EFFORTS = [['easy', 'Easy'], ['medium', 'Medium'], ['hard', 'Hard']] as const;
const COMPLAINTS = [['no', 'None'], ['yes', 'Yes, new']] as const;
const SLEEP = [['good', 'Good'], ['medium', 'So-so'], ['bad', 'Bad']] as const;
const STRESS = [['low', 'Low'], ['medium', 'Medium'], ['high', 'High']] as const;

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

/** Reports one day with a few taps. Nothing here asks a model. */
export const DayReportForm: React.FC<DayReportFormProps> = ({ coach, day, planned, isWeek, actions, onCancel, cancelLabel, isCancelling }) => {
  const [result, setResult] = useState<Result | null>(null);
  const [actual, setActual] = useState(suggestedAmount(planned));
  const [effort, setEffort] = useState<NonNullable<DayReport['effort']> | null>(null);
  const [complaints, setComplaints] = useState<'no' | 'yes'>('no');
  const [sleep, setSleep] = useState<NonNullable<DayReport['sleep']> | null>(null);
  const [stress, setStress] = useState<NonNullable<DayReport['stress']> | null>(null);

  const asksUnit = planned !== null || !isWeek;
  const needsAmount = result === 'shorter' || (result === 'as_planned' && planned === null);
  const typed = Number(actual.replace(',', '.'));
  // `typed` is 0 for an empty field and NaN for anything that is not a number.
  const unitIsComplete = result !== null && (!needsAmount || typed > 0);
  const canSave = asksUnit ? unitIsComplete : Boolean(sleep ?? stress);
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
        sleep: sleep ?? undefined,
        stress: stress ?? undefined,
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
          {wasDone && <ChoiceRow label="How did it feel?" options={EFFORTS} value={effort} onChange={setEffort} />}
          {result !== null && <ChoiceRow label="New complaints?" options={COMPLAINTS} value={complaints} onChange={setComplaints} />}
        </>
      )}
      {isWeek && (
        <>
          <ChoiceRow label="Sleep this week" options={SLEEP} value={sleep} onChange={setSleep} />
          <ChoiceRow label="Stress this week" options={STRESS} value={stress} onChange={setStress} />
        </>
      )}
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
