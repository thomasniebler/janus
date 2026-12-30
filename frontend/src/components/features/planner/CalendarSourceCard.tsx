import React, { useState } from 'react';
import axios from 'axios';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { AlertCircle, Calendar, Check, RefreshCw, Save } from 'lucide-react';
import { EVENT_CALENDARS_KEY } from '../../../lib/eventCalendars';
import { formatServerDateTime } from '../../../lib/serverTime';
import { Card, CardContent, CardHeader } from '../../ui/Card';
import { Button } from '../../ui/Button';
import { Badge } from '../../ui/Badge';
import { SyncProblem } from '../SyncProblem';
import type { GoogleCalendarOption, PlannerAccount } from '../../../types';

interface CalendarSourceCardProps {
  title: string;
  queryKey: string;
  loadCalendars: () => Promise<GoogleCalendarOption[]>;
  saveCalendars: (calendarIds: string[]) => Promise<GoogleCalendarOption[]>;
  /** The planner sources this provider backs, for the last sync time and error. */
  accounts: PlannerAccount[];
}

const requestErrorMessage = (error: unknown, fallback: string) =>
  axios.isAxiosError(error) ? ((error.response?.data as { detail?: string })?.detail ?? error.message) : fallback;

interface CalendarChecklistProps {
  calendars: GoogleCalendarOption[];
  idPrefix: string;
  isChecked: (calendar: GoogleCalendarOption) => boolean;
  onToggle: (calendar: GoogleCalendarOption) => void;
}

const CalendarChecklist: React.FC<CalendarChecklistProps> = ({ calendars, idPrefix, isChecked, onToggle }) => {
  if (calendars.length === 0) return <p className="text-gray-500">No calendars found.</p>;
  return (
    <ul className="space-y-1">
      {calendars.map((calendar) => (
        <li key={calendar.id} className="flex items-center gap-2">
          <input
            type="checkbox"
            id={`${idPrefix}-${calendar.id}`}
            checked={isChecked(calendar)}
            onChange={() => onToggle(calendar)}
            className="accent-primary"
          />
          <label htmlFor={`${idPrefix}-${calendar.id}`} className="flex items-center gap-2">
            {calendar.color && (
              <span aria-hidden="true" className="h-2.5 w-2.5 shrink-0 rounded-full border border-black/20" style={{ backgroundColor: calendar.color }} />
            )}
            {calendar.summary}
            {calendar.primary && (
              <Badge variant="secondary" className="text-xs">
                Primary
              </Badge>
            )}
            {calendar.access_role !== 'owner' && (
              <Badge variant="secondary" className="text-xs">
                Shared ({calendar.access_role})
              </Badge>
            )}
          </label>
        </li>
      ))}
    </ul>
  );
};

/** The last sync time and the sync errors of a provider's planner sources. */
const SyncStatus: React.FC<{ accounts: PlannerAccount[] }> = ({ accounts }) => {
  const lastSync = accounts
    .map((account) => account.last_sync_at)
    .filter((value): value is string => Boolean(value))
    .sort()
    .at(-1);
  return (
    <>
      {lastSync && (
        <p className="text-xs text-gray-500 dark:text-gray-400">Last synced {formatServerDateTime(lastSync)}</p>
      )}
      {accounts.map(
        (account) =>
          account.last_sync_error && <SyncProblem key={account.id} source={account.name} message={account.last_sync_error} />
      )}
    </>
  );
};

/** One provider's calendars as checkboxes: tick the ones Janus should sync into the planner. */
export const CalendarSourceCard: React.FC<CalendarSourceCardProps> = ({
  title,
  queryKey,
  loadCalendars,
  saveCalendars,
  accounts,
}) => {
  const queryClient = useQueryClient();
  const [overrides, setOverrides] = useState<Record<string, boolean>>({});
  const [message, setMessage] = useState<{ status: 'success' | 'error'; text: string } | null>(null);

  const { data: calendars, isLoading, error } = useQuery({
    queryKey: [queryKey],
    queryFn: loadCalendars,
    retry: false,
  });

  const isChecked = (calendar: GoogleCalendarOption) => overrides[calendar.id] ?? calendar.selected;
  const dirty = Object.keys(overrides).length > 0;
  const checkedIds = (calendars ?? []).filter(isChecked).map((calendar) => calendar.id);

  const save = useMutation({
    mutationFn: () => saveCalendars(checkedIds),
    onSuccess: (saved) => {
      queryClient.setQueryData([queryKey], saved);
      setOverrides({});
      setMessage({ status: 'success', text: 'Calendar selection saved. It syncs on the next sync.' });
      queryClient.invalidateQueries({ queryKey: ['planner-accounts'] });
      queryClient.invalidateQueries({ queryKey: EVENT_CALENDARS_KEY });
    },
    onError: (e) => setMessage({ status: 'error', text: requestErrorMessage(e, 'Failed to save the calendar selection.') }),
  });

  return (
    <Card>
      <CardHeader>
        <div className="flex items-center justify-between gap-3">
          <h2 className="text-lg font-bold flex items-center gap-2">
            <Calendar size={20} className="text-primary" />
            {title}
          </h2>
        </div>
      </CardHeader>
      <CardContent className="space-y-3 text-sm">
        {isLoading && <RefreshCw size={16} className="animate-spin text-primary" />}
        {error && (
          <SyncProblem message={requestErrorMessage(error, 'Could not load the calendars.')} />
        )}
        {calendars && (
          <CalendarChecklist
            calendars={calendars}
            idPrefix={queryKey}
            isChecked={isChecked}
            onToggle={(calendar) => setOverrides((prev) => ({ ...prev, [calendar.id]: !isChecked(calendar) }))}
          />
        )}
        {calendars && calendars.length > 0 && (
          <Button
            variant="secondary"
            onClick={() => save.mutate()}
            isLoading={save.isPending}
            disabled={!dirty || checkedIds.length === 0}
            icon={<Save size={16} />}
          >
            Save selection
          </Button>
        )}
        <SyncStatus accounts={accounts} />
        {message && (
          <p
            role="status"
            className={`flex items-center gap-1 ${message.status === 'success' ? 'text-green-600' : 'text-red-600'}`}
          >
            {message.status === 'success' ? <Check size={14} /> : <AlertCircle size={14} />}
            {message.text}
          </p>
        )}
      </CardContent>
    </Card>
  );
};
