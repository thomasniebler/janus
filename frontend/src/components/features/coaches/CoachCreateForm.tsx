import React, { useState } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { coachesApi, type CoachCreate, type SheetPreview } from '../../../lib/coachesApi';
import { requestErrorMessage } from '../../../lib/requestErrors';
import { Button } from '../../ui/Button';
import { Card, CardContent, CardHeader } from '../../ui/Card';
import { Input } from '../../ui/Input';
import { AllowDriveButton } from './AllowDriveButton';
import { AskJanusButton } from './AskJanusButton';
import { ChoiceRow } from './ChoiceRow';
import { FoldedFields } from './FoldedFields';
import { SheetPicker } from './SheetPicker';
import { coachesQueryKey } from './coachQuestions';

interface CoachCreateFormProps {
  /** Without a connected Google account the Google Sheet plan is not offered. */
  googleConnected: boolean;
  driveAllowed: boolean;
  onClose: () => void;
}

const SOURCES = [['sheet', 'From a Google Sheet'], ['weekly', 'A number of times a week']] as const;

const TOPICS = ['Running', 'Strength', 'Instrument', 'Language'];

const EMPTY = { name: '', goal: '', goal_date: '', unit: 'min', weekly_units: '3', unit_amount: '20', ask_at: '19:30' };

const sheetFields = (preview: SheetPreview | null): Partial<CoachCreate> => ({
  sheet_id: preview?.id,
  sheet_title: preview?.title,
  sheet_tab: preview?.tab ?? undefined,
  sheet_columns: preview?.columns ?? undefined,
});

type FormValues = typeof EMPTY;

interface CoachFieldsProps {
  form: FormValues;
  isSheet: boolean;
  mayShorten: boolean;
  onChange: (form: FormValues) => void;
  onMayShorten: (mayShorten: boolean) => void;
}

const CoachFields: React.FC<CoachFieldsProps> = ({ form, isSheet, mayShorten, onChange, onMayShorten }) => {
  const text = (key: keyof FormValues) => ({
    value: form[key],
    onChange: (event: React.ChangeEvent<HTMLInputElement>) => onChange({ ...form, [key]: event.target.value }),
  });
  return (
    <div className="space-y-4">
      <div className="grid gap-4 sm:grid-cols-2">
        {!isSheet && (
          <>
            <Input label="How often a week" type="number" min={1} max={7} required {...text('weekly_units')} />
            <Input label={`How much each time (${form.unit || 'min'})`} type="number" min={1} step="any" required {...text('unit_amount')} />
          </>
        )}
        <Input label="Goal (optional)" maxLength={300} {...text('goal')} />
        <Input label="Goal date (optional)" type="date" {...text('goal_date')} />
      </div>
      <FoldedFields label={`More settings: asks at ${form.ask_at || '…'}, counts in ${form.unit || 'min'}`}>
        <div className="space-y-4">
          <div className="grid gap-4 sm:grid-cols-2">
            <Input label="Evening question at" type="time" required {...text('ask_at')} />
            <Input label="Counted in" required maxLength={20} {...text('unit')} />
          </div>
          <label className="flex min-h-11 items-center gap-3 text-sm">
            <input type="checkbox" className="size-5" checked={mayShorten} onChange={(event) => onMayShorten(event.target.checked)} />
            After a hard week, shorten the next one without asking me. Every change can be undone.
          </label>
        </div>
      </FoldedFields>
    </div>
  );
};

/** What the coach is for: typed, or one of the usual topics with a tap. */
const TopicField: React.FC<{ value: string; onChange: (value: string) => void }> = ({ value, onChange }) => (
  <div className="space-y-2">
    <Input label="What is the coach for?" required maxLength={80} placeholder="Running" value={value} onChange={(event) => onChange(event.target.value)} />
    <div role="group" aria-label="Examples" className="flex flex-wrap gap-2">
      {TOPICS.map((topic) => (
        <Button key={topic} type="button" size="sm" variant="outline" onClick={() => onChange(topic)}>
          {topic}
        </Button>
      ))}
    </div>
  </div>
);

/** Starts a coach, in chat with Janus or right here: what it is for, where the plan is, and when it may ask. */
export const CoachCreateForm: React.FC<CoachCreateFormProps> = ({ googleConnected, driveAllowed, onClose }) => {
  const queryClient = useQueryClient();
  const [source, setSource] = useState<CoachCreate['source']>(googleConnected ? 'sheet' : 'weekly');
  const [preview, setPreview] = useState<SheetPreview | null>(null);
  const [form, setForm] = useState(EMPTY);
  const [mayShorten, setMayShorten] = useState(true);
  const create = useMutation({
    mutationFn: async (body: CoachCreate) => (await coachesApi.create(body)).data,
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: coachesQueryKey });
      onClose();
    },
  });
  const isSheet = source === 'sheet';
  const hasPlan = !isSheet || Boolean(preview?.columns);
  const isReady = hasPlan && form.name.trim() !== '';

  const start = (event: React.FormEvent) => {
    event.preventDefault();
    if (!isReady) return;
    create.mutate({
      name: form.name.trim(),
      goal: form.goal.trim() || undefined,
      goal_date: form.goal_date || undefined,
      source,
      unit: form.unit.trim() || 'min',
      timezone: Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC',
      ask_at: form.ask_at,
      may_shorten: mayShorten,
      ...(isSheet ? sheetFields(preview) : { weekly_units: Number(form.weekly_units), unit_amount: Number(form.unit_amount) }),
    });
  };

  return (
    <Card role="region" aria-label="New coach">
      <CardHeader>
        <h2 className="text-xl font-bold">New coach</h2>
      </CardHeader>
      <CardContent>
        <form onSubmit={start} className="space-y-6">
          <TopicField value={form.name} onChange={(name) => setForm({ ...form, name })} />
          <AskJanusButton topic={[form.name, form.goal].map((part) => part.trim()).filter(Boolean).join(', ')} />
          <h3 className="border-t border-gray-200 pt-5 font-bold dark:border-gray-700">Or set it up here</h3>
          {googleConnected && <ChoiceRow label="Where is the plan?" options={SOURCES} value={source} onChange={setSource} />}
          {isSheet && !driveAllowed && (
            <div className="space-y-3">
              <p className="text-sm">I need your permission for Google Drive once. A coach writes only into its own sheet.</p>
              <AllowDriveButton />
            </div>
          )}
          {isSheet && driveAllowed && <SheetPicker preview={preview} onChange={setPreview} />}
          {hasPlan && <CoachFields form={form} isSheet={isSheet} mayShorten={mayShorten} onChange={setForm} onMayShorten={setMayShorten} />}
          <div className="flex flex-wrap gap-2.5">
            {hasPlan && (
              <Button type="submit" size="lg" variant="secondary" disabled={!isReady} isLoading={create.isPending}>
                Start coach
              </Button>
            )}
            <Button type="button" size="lg" variant="ghost" onClick={onClose}>
              Cancel
            </Button>
          </div>
          {create.isError && (
            <p role="alert" className="text-sm font-medium text-red-600 dark:text-red-400">
              {requestErrorMessage(create.error, 'The coach could not be started.')}
            </p>
          )}
        </form>
      </CardContent>
    </Card>
  );
};
