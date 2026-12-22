import React, { useState } from 'react';
import { AlertCircle, AlertTriangle, Check, Palmtree, RefreshCw } from 'lucide-react';
import { describeHeld, formatVacationDays, useVacation } from '../../hooks/useVacation';
import type { VacationDates, VacationPeriod, VacationStatus } from '../../lib/vacationApi';
import { Button } from '../ui/Button';
import { Card, CardContent, CardHeader } from '../ui/Card';
import { Input } from '../ui/Input';

const ALERT_PROBLEMS: Record<NonNullable<VacationStatus['alerts_problem']>, string> = {
  whatsapp:
    'Urgent alerts cannot be sent: turn on WhatsApp alerts and enter your number in the Secretary card above, and connect a WhatsApp account.',
  worker: 'Urgent alerts cannot be sent: the trigger worker is switched off on this server.',
  disabled: 'Urgent alerts are off: the “Vacation urgent check” trigger is disabled (Settings → Triggers).',
};

const SOURCE_NAMES = { teams: 'Teams', calendar: 'your calendar' } as const;

const PHASES = {
  proposed: 'Proposed',
  planned: 'Planned',
  active: 'You are away',
  preparing_digest: 'You are back: Janus is writing your digest',
} as const;

const header = (
  <CardHeader>
    <div className="space-y-2">
      <h2 className="text-xl font-bold flex items-center gap-2">
        <Palmtree size={24} className="text-primary" />
        Vacation Mode
      </h2>
      <p className="text-sm text-gray-500 dark:text-gray-400">
        While you are away, Janus collects mail, Teams messages, calendar changes and its own findings without
        notifying you. When you are back, you get one digest grouped by topic. Only something that cannot wait is sent
        to your own WhatsApp.
      </p>
    </div>
  </CardHeader>
);

const Warning: React.FC<{ children: React.ReactNode }> = ({ children }) => (
  <p className="flex items-start gap-2 text-sm text-amber-700 dark:text-amber-300">
    <AlertTriangle size={16} className="mt-0.5 shrink-0" />
    <span>{children}</span>
  </p>
);

const DateFields: React.FC<{
  dates: VacationDates;
  firstDayLocked?: boolean;
  onChange: (dates: VacationDates) => void;
}> = ({ dates, firstDayLocked, onChange }) => (
  <div className="grid gap-4 sm:grid-cols-2">
    <Input
      type="date"
      label="First day away"
      value={dates.start_date}
      disabled={firstDayLocked}
      onChange={(event) => onChange({ start_date: event.target.value, end_date: dates.end_date })}
    />
    <Input
      type="date"
      label="Last day away"
      min={dates.start_date || undefined}
      value={dates.end_date}
      onChange={(event) => onChange({ start_date: dates.start_date, end_date: event.target.value })}
    />
  </div>
);

type Vacation = ReturnType<typeof useVacation>;

const Proposals: React.FC<{ vacation: Vacation; proposals: VacationPeriod[] }> = ({ vacation, proposals }) => (
  <ul className="space-y-3" aria-label="Vacations found in your calendar">
    {proposals.map((proposal) => {
      const title = proposal.title ?? 'Vacation';
      return (
        <li
          key={proposal.id}
          className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-gray-200 p-3 dark:border-gray-700"
        >
          <div className="min-w-0">
            <p className="font-bold break-words">{title}</p>
            <p className="text-xs text-gray-500 dark:text-gray-400">
              {formatVacationDays(proposal)} · found in your calendar
            </p>
          </div>
          <div className="flex gap-2">
            <Button
              size="sm"
              disabled={Boolean(vacation.changing)}
              aria-label={`Turn on for ${title}`}
              onClick={() => vacation.change({ kind: 'confirm', id: proposal.id })}
            >
              Turn on
            </Button>
            <Button
              size="sm"
              variant="ghost"
              disabled={Boolean(vacation.changing)}
              aria-label={`Dismiss ${title}`}
              onClick={() => vacation.change({ kind: 'dismiss', id: proposal.id })}
            >
              Dismiss
            </Button>
          </div>
        </li>
      );
    })}
  </ul>
);

const CurrentPeriod: React.FC<{ current: VacationPeriod; held: VacationStatus['held'] }> = ({ current, held }) => (
  <div>
    <p className="font-bold">
      {PHASES[current.phase]}: {formatVacationDays(current)}
    </p>
    {held && <p className="text-sm text-gray-500 dark:text-gray-400">{describeHeld(held)}</p>}
  </div>
);

const DatesForm: React.FC<{ vacation: Vacation; current: VacationPeriod | null }> = ({ vacation, current }) => {
  const { change, changing, endVacation } = vacation;
  const [draft, setDraft] = useState<VacationDates | null>(null);
  const dates = draft ?? current ?? { start_date: '', end_date: '' };
  const complete = Boolean(dates.start_date && dates.end_date);
  const busy = Boolean(changing);

  const save = (event: React.FormEvent) => {
    event.preventDefault();
    if (!draft) return;
    change(current ? { kind: 'reschedule', id: current.id, dates: draft } : { kind: 'plan', dates: draft }, {
      onSuccess: () => setDraft(null),
    });
  };

  return (
    <form className="space-y-4" onSubmit={save}>
      <DateFields dates={dates} firstDayLocked={current?.phase === 'active'} onChange={setDraft} />
      <div className="flex flex-wrap gap-2">
        <Button
          type="submit"
          disabled={busy || !draft || !complete}
          isLoading={changing?.kind === 'plan' || changing?.kind === 'reschedule'}
        >
          {current ? 'Save dates' : 'Plan vacation'}
        </Button>
        {current && (
          <Button
            type="button"
            variant="outline"
            disabled={busy}
            isLoading={changing?.kind === 'end'}
            onClick={() => {
              setDraft(null);
              endVacation(current);
            }}
          >
            {current.phase === 'active' ? 'End vacation now' : 'Cancel vacation'}
          </Button>
        )}
      </div>
    </form>
  );
};

const Limits: React.FC<{ status: VacationStatus }> = ({ status }) => (
  <div className="space-y-2">
    {status.alerts_problem && <Warning>{ALERT_PROBLEMS[status.alerts_problem]}</Warning>}
    {status.unreadable.length > 0 && (
      <Warning>
        Janus could not read {status.unreadable.map((source) => SOURCE_NAMES[source]).join(' and ')} on the last try.
        It keeps trying, and the digest names what is missing.
      </Warning>
    )}
    {!status.teams_available && (
      <p className="text-xs text-gray-500 dark:text-gray-400">
        Teams messages are not collected: this needs the server&apos;s Microsoft sign-in and an administrator account.
      </p>
    )}
  </div>
);

const VipForm: React.FC<{ vacation: Vacation; senders: string }> = ({ vacation, senders }) => {
  const [draft, setDraft] = useState<string | null>(null);
  const save = (event: React.FormEvent) => {
    event.preventDefault();
    vacation.change({ kind: 'vip', senders: draft ?? '' }, { onSuccess: () => setDraft(null) });
  };
  return (
    <form className="space-y-3" onSubmit={save}>
      <Input
        label="VIP senders"
        placeholder="Mum, boss@example.com, @school.example"
        maxLength={4000}
        value={draft ?? senders.replace(/\s*\n\s*/g, ', ')}
        onChange={(event) => setDraft(event.target.value)}
      />
      <p className="text-xs text-gray-500 dark:text-gray-400">
        Names, addresses or domains, separated by commas. Urgent messages from them are more likely to reach you on
        WhatsApp; not every message does. Anyone can use someone&apos;s name, so an address is safer.
      </p>
      <Button
        type="submit"
        variant="secondary"
        disabled={Boolean(vacation.changing) || draft === null}
        isLoading={vacation.changing?.kind === 'vip'}
      >
        Save VIP senders
      </Button>
    </form>
  );
};

const Feedback: React.FC<{ vacation: Vacation }> = ({ vacation: { error, saved } }) => {
  if (error) {
    return (
      <p role="alert" className="flex items-center gap-2 text-sm font-medium text-red-600 dark:text-red-400">
        <AlertCircle size={20} />
        {error}
      </p>
    );
  }
  if (!saved) return null;
  return (
    <p role="status" className="flex items-center gap-2 text-sm font-medium text-green-600 dark:text-green-400">
      <Check size={20} />
      {saved.kind === 'vip' ? 'VIP senders saved.' : 'Vacation mode updated.'}
    </p>
  );
};

/** Settings → Daily Briefing: plan, change and end a vacation, answer calendar proposals, and name VIP senders. */
export const VacationSettings: React.FC = () => {
  const vacation = useVacation();
  const { query, status, dialog } = vacation;

  if (!status) {
    return (
      <Card>
        {header}
        <CardContent className="min-h-32 flex items-center justify-center">
          {query.isError ? (
            <p role="alert" className="flex items-center gap-3 text-sm font-medium text-red-600 dark:text-red-400">
              <AlertCircle size={20} />
              Could not load vacation mode.
            </p>
          ) : (
            <RefreshCw className="animate-spin text-primary" />
          )}
        </CardContent>
      </Card>
    );
  }

  const { current, proposals } = status;
  return (
    <Card>
      {header}
      <CardContent className="space-y-6">
        {proposals.length > 0 && <Proposals vacation={vacation} proposals={proposals} />}
        {current && <CurrentPeriod current={current} held={status.held} />}
        {current?.phase !== 'preparing_digest' && <DatesForm vacation={vacation} current={current} />}
        <Limits status={status} />
        <VipForm vacation={vacation} senders={status.vip_senders} />
        <Feedback vacation={vacation} />
        {dialog}
      </CardContent>
    </Card>
  );
};
