import React, { useState } from 'react';
import type { Coach, CoachUpdate } from '../../../lib/coachesApi';
import { Button } from '../../ui/Button';
import { Input } from '../../ui/Input';
import type { CoachActions } from './coachQuestions';

interface CoachSettingsProps {
  coach: Coach;
  actions: CoachActions;
  onDelete: () => void;
}

const RULES = [
  ['min_done_percent', 'Yellow when less than … % was done', 30, 100],
  ['max_hard', 'Yellow after more than … hard units', 1, 7],
  ['yellow_cut', 'Yellow shortens the next week by … %', 0, 50],
  ['red_cut', 'Red shortens the next week by … %', 10, 100],
] as const;

/** A limit is only shown where this kind of coach can reach it: no effort asked, no hard units; no shortening, no cuts. */
const isShown = (kind: Coach['definition'], key: (typeof RULES)[number][0]) => {
  if (key === 'max_hard') return kind.asks_effort;
  if (key === 'yellow_cut' || key === 'red_cut') return kind.can_shorten;
  return true;
};

/** Everything about a coach that can change later; the plan itself stays where it is. */
export const CoachSettings: React.FC<CoachSettingsProps> = ({ coach, actions, onDelete }) => {
  const [form, setForm] = useState({
    name: coach.name,
    goal: coach.goal ?? '',
    goal_date: coach.goal_date ?? '',
    ask_at: coach.ask_at,
    may_shorten: coach.may_shorten,
    weekly_units: String(coach.weekly_units ?? ''),
    unit_amount: String(coach.unit_amount ?? ''),
    rules: Object.fromEntries(RULES.map(([key]) => [key, String(coach.rules[key])])) as Record<(typeof RULES)[number][0], string>,
  });
  const text = (key: 'name' | 'goal' | 'goal_date' | 'ask_at' | 'weekly_units' | 'unit_amount') => ({
    value: form[key],
    onChange: (event: React.ChangeEvent<HTMLInputElement>) => setForm({ ...form, [key]: event.target.value }),
  });

  const save = (event: React.FormEvent) => {
    event.preventDefault();
    const values: CoachUpdate = {
      name: form.name.trim(),
      goal: form.goal.trim() || null,
      goal_date: form.goal_date || null,
      ask_at: form.ask_at,
      may_shorten: form.may_shorten,
      rules: {
        min_done_percent: Number(form.rules.min_done_percent),
        max_hard: Number(form.rules.max_hard),
        yellow_cut: Number(form.rules.yellow_cut),
        red_cut: Number(form.rules.red_cut),
      },
    };
    if (coach.source === 'weekly') {
      values.weekly_units = Number(form.weekly_units);
      values.unit_amount = Number(form.unit_amount);
    }
    actions.run({ kind: 'update', values });
  };

  return (
    <form onSubmit={save} className="space-y-4">
      <div className="grid gap-4 sm:grid-cols-2">
        <Input label="Name" required maxLength={80} {...text('name')} />
        <Input label="Evening question at" type="time" required {...text('ask_at')} />
        <Input label="Goal" maxLength={300} {...text('goal')} />
        <Input label="Goal date" type="date" {...text('goal_date')} />
        {coach.source === 'weekly' && (
          <>
            <Input label="Units per week" type="number" min={1} max={7} required {...text('weekly_units')} />
            <Input label={`One unit (${coach.unit})`} type="number" min={1} step="any" required {...text('unit_amount')} />
          </>
        )}
        {RULES.filter(([key]) => isShown(coach.definition, key)).map(([key, label, min, max]) => (
          <Input
            key={key}
            label={label}
            type="number"
            min={min}
            max={max}
            required
            value={form.rules[key]}
            onChange={(event) => setForm({ ...form, rules: { ...form.rules, [key]: event.target.value } })}
          />
        ))}
      </div>
      {coach.definition.can_shorten && (
        <label className="flex min-h-11 items-center gap-3 text-sm">
          <input type="checkbox" className="size-5" checked={form.may_shorten} onChange={(event) => setForm({ ...form, may_shorten: event.target.checked })} />
          Shorten the next week without asking me. Every change can be undone.
        </label>
      )}
      <div className="flex flex-wrap gap-2.5">
        <Button type="submit" isLoading={actions.running?.kind === 'update'}>Save settings</Button>
        <Button type="button" variant="danger" onClick={onDelete}>Delete coach</Button>
      </div>
      {actions.done?.kind === 'update' && <p role="status" className="text-sm">Saved.</p>}
    </form>
  );
};
