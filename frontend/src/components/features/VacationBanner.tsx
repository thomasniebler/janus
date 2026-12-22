import React from 'react';
import { Palmtree } from 'lucide-react';
import { Link } from 'react-router-dom';
import { describeHeld, formatVacationDays, useVacation } from '../../hooks/useVacation';
import { formatServerDate } from '../../lib/serverTime';
import type { VacationPeriod, VacationStatus } from '../../lib/vacationApi';
import { Button } from '../ui/Button';
import { Card } from '../ui/Card';

type Vacation = ReturnType<typeof useVacation>;

const Line: React.FC<{ vacation: Vacation; title: string; text: string; children?: React.ReactNode }> = ({
  vacation,
  title,
  text,
  children,
}) => (
  <Card role="region" aria-label="Vacation mode" className="flex flex-wrap items-center gap-4 p-4">
    <Palmtree size={24} className="shrink-0 text-primary" aria-hidden />
    <div className="min-w-0 flex-1 basis-64">
      <p className="font-bold break-words">{title}</p>
      <p className="text-sm text-gray-500 dark:text-gray-400 break-words">{text}</p>
      {vacation.error && (
        <p role="alert" className="text-sm text-red-600 dark:text-red-400">
          {vacation.error}
        </p>
      )}
    </div>
    <div className="flex flex-wrap items-center gap-2">
      {children}
      <Link to="/settings?tab=briefing" className="text-sm font-medium text-primary hover:underline">
        Settings
      </Link>
    </div>
    {vacation.dialog}
  </Card>
);

const Active: React.FC<{ vacation: Vacation; status: VacationStatus; current: VacationPeriod }> = ({
  vacation,
  status,
  current,
}) => (
  <Line
    vacation={vacation}
    title={`Vacation mode is on until ${formatServerDate(current.end_date, { dateStyle: 'medium' })}`}
    text={`${status.held ? describeHeld(status.held) : ''} ${
      status.alerts_ready
        ? 'Only urgent topics reach you on WhatsApp.'
        : 'Urgent alerts cannot reach you on WhatsApp: see Settings.'
    }`}
  >
    <Button
      variant="outline"
      onClick={() => vacation.endVacation(current)}
      isLoading={vacation.changing?.kind === 'end'}
    >
      End now
    </Button>
  </Line>
);

const Proposal: React.FC<{ vacation: Vacation; proposal: VacationPeriod }> = ({ vacation, proposal }) => (
  <Line
    vacation={vacation}
    title={`Turn on vacation mode for ${formatVacationDays(proposal)}?`}
    text={`Your calendar shows “${proposal.title ?? 'Vacation'}”. Janus collects everything for one digest when you are back.`}
  >
    <Button
      onClick={() => vacation.change({ kind: 'confirm', id: proposal.id })}
      disabled={Boolean(vacation.changing)}
    >
      Turn on
    </Button>
    <Button
      variant="ghost"
      onClick={() => vacation.change({ kind: 'dismiss', id: proposal.id })}
      disabled={Boolean(vacation.changing)}
    >
      Dismiss
    </Button>
  </Line>
);

/** The Dashboard's vacation line: a proposal from the calendar, or what is held while away. Otherwise nothing. */
export const VacationBanner: React.FC = () => {
  const vacation = useVacation();
  const { status } = vacation;
  if (!status) return null;
  const { current, proposals } = status;
  if (current?.phase === 'active') return <Active vacation={vacation} status={status} current={current} />;
  if (current?.phase === 'preparing_digest') {
    return (
      <Line
        vacation={vacation}
        title="Welcome back"
        text="Janus is writing your vacation digest. It opens as a new conversation in Chat."
      />
    );
  }
  return proposals.length > 0 ? <Proposal vacation={vacation} proposal={proposals[0]} /> : null;
};
