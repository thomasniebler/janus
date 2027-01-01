import React from 'react';
import { Undo2 } from 'lucide-react';
import type { Coach, CoachChange, CoachDay, CoachWeek } from '../../../lib/coachesApi';
import { formatServerDate } from '../../../lib/serverTime';
import { Button } from '../../ui/Button';
import type { CoachActions } from './coachQuestions';
import { amount, dayLabel } from './coachText';

interface CoachWeekViewProps {
  coach: Coach;
  week: CoachWeek;
  title: string;
  actions: CoachActions;
}

const UndoButton: React.FC<{ change: CoachChange; what: string; actions: CoachActions }> = ({ change, what, actions }) => (
  <Button
    size="sm"
    variant="ghost"
    icon={<Undo2 size={14} aria-hidden />}
    aria-label={`Undo the shortening of ${what}`}
    isLoading={actions.running?.kind === 'undo' && actions.running.changeId === change.id}
    disabled={Boolean(actions.running)}
    onClick={() => actions.run({ kind: 'undo', changeId: change.id })}
  >
    Undo
  </Button>
);

const reported = (day: CoachDay, unit: string): string | null => {
  if (day.result === null || day.actual === null) return null;
  const { watch } = day;
  const measured = watch && [
    unit === 'km' ? `${watch.minutes} min` : watch.km && `${amount(watch.km)} km`,
    watch.pulse && `pulse ${watch.pulse}`,
  ];
  const parts = [day.result === 'dropped' ? 'not done' : `${amount(day.actual)} ${unit} done`, ...(measured ?? []), day.effort, day.complaints ? 'complaints' : null];
  return `${parts.filter(Boolean).join(', ')}${watch ? '\u00a0·\u00a0Polar' : ''}`;
};

const DayRow: React.FC<{ coach: Coach; day: CoachDay; undo?: CoachChange; actions: CoachActions }> = ({ coach, day, undo, actions }) => {
  const done = reported(day, coach.unit);
  const isToday = day.day === coach.today;
  return (
    <li className={`flex min-h-11 flex-wrap items-center gap-x-3 gap-y-0.5 py-1.5 ${isToday ? 'font-semibold' : ''}`}>
      <span className="w-28 shrink-0">{isToday ? 'Today' : dayLabel(day.day)}</span>
      <span className="min-w-0 flex-1 break-words">
        {day.planned_before !== null && (
          <s className="mr-1.5 opacity-70">
            <span className="sr-only">instead of </span>
            {amount(day.planned_before)}
          </s>
        )}
        {day.text ?? (day.planned !== null ? `${amount(day.planned)} ${coach.unit}` : 'nothing planned')}
        {done && <span className="block text-sm font-normal">{done}</span>}
      </span>
      {undo && <UndoButton change={undo} what={dayLabel(day.day)} actions={actions} />}
    </li>
  );
};

/** One week: the plan, what was reported, and what the coach shortened, each with its way back. */
export const CoachWeekView: React.FC<CoachWeekViewProps> = ({ coach, week, title, actions }) => {
  const changes = coach.changes.filter((change) => change.can_undo);
  const forWeek = changes.find((change) => change.day === null && change.week_start === week.start);
  const share = week.planned > 0 ? Math.min(100, Math.round((week.actual / week.planned) * 100)) : 0;
  const isCurrent = week.start <= coach.today;
  const dates = `${formatServerDate(week.start, { month: 'short', day: 'numeric' })} – ${formatServerDate(week.end, { month: 'short', day: 'numeric' })}`;
  return (
    <section aria-label={title} className="space-y-2">
      <div className="flex flex-wrap items-baseline justify-between gap-x-3">
        <h3 className="font-bold">{title}</h3>
        <p className="text-sm text-gray-500 dark:text-gray-400">{[dates, week.phase].filter(Boolean).join(' · ')}</p>
      </div>
      <p className="text-sm">
        {isCurrent
          ? `${amount(week.actual)} of ${amount(week.planned)} ${coach.unit}, ${week.units_done} of ${week.units_planned} units`
          : `${amount(week.planned)} ${coach.unit} in ${week.units_planned} ${week.units_planned === 1 ? 'unit' : 'units'}`}
        {forWeek && forWeek.old !== null && ` (instead of ${amount(forWeek.old)})`}
      </p>
      {forWeek && <UndoButton change={forWeek} what="this week" actions={actions} />}
      {isCurrent && (
        <div role="progressbar" aria-label="Done this week" aria-valuenow={share} aria-valuemin={0} aria-valuemax={100} className="h-2 overflow-hidden rounded-full bg-gray-200 dark:bg-gray-700">
          <div className="h-full rounded-full bg-primary uiv4:bg-v4-orange" style={{ width: `${share}%` }} />
        </div>
      )}
      {week.days.length > 0 && (
        <ul className="divide-y divide-gray-200 dark:divide-gray-700">
          {week.days.map((day) => (
            <DayRow key={day.day} coach={coach} day={day} undo={changes.find((change) => change.day === day.day)} actions={actions} />
          ))}
        </ul>
      )}
      {week.note && <p className="text-sm text-gray-500 dark:text-gray-400 break-words">{week.note}</p>}
    </section>
  );
};
