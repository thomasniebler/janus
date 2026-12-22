import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { requestErrorMessage } from '../lib/requestErrors';
import { formatServerDate } from '../lib/serverTime';
import { vacationApi, type VacationDates, type VacationPeriod, type VacationStatus } from '../lib/vacationApi';
import { useConfirmDialog } from './useConfirmDialog';

const vacationQueryKey = ['vacation'] as const;

type VacationChange =
  | { kind: 'plan'; dates: VacationDates }
  | { kind: 'reschedule'; id: number; dates: VacationDates }
  | { kind: 'confirm' | 'dismiss' | 'end'; id: number }
  | { kind: 'vip'; senders: string };

const send = (change: VacationChange) => {
  switch (change.kind) {
    case 'plan':
      return vacationApi.plan({ ...change.dates, timezone: Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC' });
    case 'reschedule':
      return vacationApi.reschedule(change.id, change.dates);
    case 'vip':
      return vacationApi.saveVipSenders(change.senders);
    default:
      return vacationApi[change.kind](change.id);
  }
};

/** "Aug 3, 2026 – Aug 14, 2026" in the viewer's locale. */
export const formatVacationDays = (period: VacationDates): string => {
  const options: Intl.DateTimeFormatOptions = { dateStyle: 'medium' };
  const first = formatServerDate(period.start_date, options);
  const last = formatServerDate(period.end_date, options);
  return first === last ? `${first}` : `${first} – ${last}`;
};

/** "Held for your digest: 12 mails, 3 Teams messages." */
export const describeHeld = (held: NonNullable<VacationStatus['held']>): string => {
  const count = (value: number, one: string, many: string) => (value ? [`${value} ${value === 1 ? one : many}`] : []);
  const parts = [
    ...count(held.mail, 'mail', 'mails'),
    ...count(held.teams, 'Teams message', 'Teams messages'),
    ...count(held.calendar, 'calendar change', 'calendar changes'),
    ...count(held.janus, 'message from Janus', 'messages from Janus'),
  ];
  return parts.length ? `Held for your digest: ${parts.join(', ')}.` : 'Nothing is held for your digest yet.';
};

/** Vacation mode's status and changes, shared by the settings card and the Dashboard banner. */
export function useVacation() {
  const queryClient = useQueryClient();
  const { confirm, dialog } = useConfirmDialog();
  const query = useQuery({ queryKey: vacationQueryKey, queryFn: async () => (await vacationApi.get()).data });
  const mutation = useMutation({
    mutationFn: async (change: VacationChange) => (await send(change)).data,
    onSuccess: (status) => queryClient.setQueryData(vacationQueryKey, status),
  });

  /** Ending cannot be undone for a running vacation, so that one asks first. */
  const endVacation = (period: VacationPeriod) => {
    const end = () => mutation.mutate({ kind: 'end', id: period.id });
    if (period.phase !== 'active') {
      end();
      return;
    }
    confirm({
      title: 'End vacation now?',
      message: 'Janus writes your digest now, and briefings and notifications start again.',
      confirmLabel: 'End vacation',
      onConfirm: end,
    });
  };

  return {
    query,
    status: query.data,
    change: mutation.mutate,
    changing: mutation.isPending ? mutation.variables : undefined,
    saved: mutation.isSuccess ? mutation.variables : undefined,
    error: mutation.isError ? requestErrorMessage(mutation.error, 'Could not change vacation mode.') : null,
    endVacation,
    dialog,
  };
}
