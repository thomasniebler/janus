import React, { useState } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { coachesApi, type CoachCreate, type SheetPreview } from '../../../lib/coachesApi';
import { requestErrorMessage } from '../../../lib/requestErrors';
import { Button } from '../../ui/Button';
import { Card, CardContent, CardHeader } from '../../ui/Card';
import { Input } from '../../ui/Input';
import { AllowDriveButton } from './AllowDriveButton';
import { ChoiceRow } from './ChoiceRow';
import { SheetPicker } from './SheetPicker';
import { coachesQueryKey } from './coachQuestions';

interface CoachCreateFormProps {
  /** Without a connected Google account the Google Sheet plan is not offered. */
  googleConnected: boolean;
  driveAllowed: boolean;
  onClose: () => void;
}

const SOURCES = [['sheet', 'From a Google Sheet'], ['weekly', 'So many times a week']] as const;

const EMPTY = { name: '', goal: '', goal_date: '', unit: 'min', weekly_units: '3', unit_amount: '20', ask_at: '19:30' };

const sheetFields = (preview: SheetPreview | null): Partial<CoachCreate> => ({
  sheet_id: preview?.id,
  sheet_title: preview?.title,
  sheet_tab: preview?.tab ?? undefined,
  sheet_columns: preview?.columns ?? undefined,
});

const CoachFields: React.FC<{ form: typeof EMPTY; isSheet: boolean; onChange: (form: typeof EMPTY) => void }> = ({ form, isSheet, onChange }) => {
  const text = (key: keyof typeof EMPTY) => ({
    value: form[key],
    onChange: (event: React.ChangeEvent<HTMLInputElement>) => onChange({ ...form, [key]: event.target.value }),
  });
  return (
    <div className="grid gap-4 sm:grid-cols-2">
      <Input label="What is the coach for?" required maxLength={80} placeholder={isSheet ? 'Running' : 'Guitar'} {...text('name')} />
      <Input label="Goal" maxLength={300} {...text('goal')} />
      <Input label="Goal date" type="date" {...text('goal_date')} />
      <Input label="Evening question at" type="time" required {...text('ask_at')} />
      <Input label="Counted in" required maxLength={20} {...text('unit')} />
      {!isSheet && (
        <>
          <Input label="Units per week" type="number" min={1} max={7} required {...text('weekly_units')} />
          <Input label={`One unit (${form.unit || 'min'})`} type="number" min={1} step="any" required {...text('unit_amount')} />
        </>
      )}
    </div>
  );
};

/** Starts a coach: where the plan is, what it is for, and when it may ask. Starting it is the only approval. */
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
          {googleConnected && <ChoiceRow label="Where is the plan?" options={SOURCES} value={source} onChange={setSource} />}
          {isSheet && !driveAllowed && (
            <div className="space-y-3">
              <p className="text-sm">I need your permission for Google Drive once. I read your files, and write only into the sheet of a coach.</p>
              <AllowDriveButton />
            </div>
          )}
          {isSheet && driveAllowed && <SheetPicker preview={preview} onChange={setPreview} />}
          {hasPlan && (
            <>
              <CoachFields form={form} isSheet={isSheet} onChange={setForm} />
              <label className="flex min-h-11 items-center gap-3 text-sm">
                <input type="checkbox" className="size-5" checked={mayShorten} onChange={(event) => setMayShorten(event.target.checked)} />
                After a hard week, shorten the next one without asking me. Every change can be undone.
              </label>
            </>
          )}
          <div className="flex flex-wrap gap-2.5">
            {hasPlan && (
              <Button type="submit" size="lg" disabled={!isReady} isLoading={create.isPending}>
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
