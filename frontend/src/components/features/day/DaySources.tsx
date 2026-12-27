import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { RefreshCw } from 'lucide-react';
import { Link } from 'react-router-dom';

import { connectionsApi, plannerApi } from '../../../api';
import { formatServerDateTime } from '../../../lib/serverTime';
import type { PlannerAccount } from '../../../types';
import { PLAN_QUERY_KEYS } from './dayQueries';

const SOURCES_PATH = '/settings?tab=connections&sub=calendar';
const linkClass = 'underline underline-offset-2 hover:text-primary';

const lastSync = (accounts: PlannerAccount[]): string | null => {
  const latest = accounts.map((account) => account.last_sync_at).filter(Boolean).sort().at(-1);
  return formatServerDateTime(latest, { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });
};

/** One quiet line: which calendars feed the page, when they last synced, and what went wrong. */
export const DaySources: React.FC = () => {
  const queryClient = useQueryClient();
  const [syncError, setSyncError] = useState<string | null>(null);
  const { data: accounts } = useQuery({
    queryKey: ['planner-accounts'],
    queryFn: async () => (await plannerApi.getAccounts()).data,
  });
  const { data: overview } = useQuery({
    queryKey: ['connections'],
    queryFn: async () => (await connectionsApi.getOverview()).data,
  });
  const sync = useMutation({
    mutationFn: async () => (await plannerApi.syncNow()).data,
    onMutate: () => setSyncError(null),
    onSuccess: async (result) => {
      if (result.errors.length > 0) setSyncError(result.errors.join(' '));
      await Promise.all(
        [...PLAN_QUERY_KEYS, ['planner-accounts']].map((queryKey) => queryClient.invalidateQueries({ queryKey }))
      );
    },
    onError: () => setSyncError('The sync failed. Check the server log.'),
  });

  if (!accounts || !overview) return null;
  const names = [
    ...(overview.google.connected ? ['Google'] : []),
    ...(overview.microsoft.connected ? ['Outlook'] : []),
  ];
  if (names.length === 0 && accounts.length === 0) {
    return (
      <p className="px-2 text-[13px] text-gray-500 dark:text-gray-400">
        Only your own events and tasks. <Link to={SOURCES_PATH} className={linkClass}>Connect a calendar</Link>
      </p>
    );
  }
  const synced = lastSync(accounts);
  const error = syncError ?? accounts.find((account) => account.last_sync_error)?.last_sync_error;
  return (
    <div className="space-y-1 px-2 text-[13px] text-gray-500 dark:text-gray-400">
      <p className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <span>
          {names.length > 0 ? names.join(' and ') : accounts.map((account) => account.name).join(', ')}
          {synced ? `, synced ${synced}` : ', not synced yet'}
        </span>
        <button type="button" onClick={() => sync.mutate()} disabled={sync.isPending} className={`inline-flex items-center gap-1 ${linkClass}`}>
          <RefreshCw size={13} className={sync.isPending ? 'animate-spin' : ''} aria-hidden="true" />
          Sync now
        </button>
        <Link to={SOURCES_PATH} className={linkClass}>Sources</Link>
      </p>
      {error && <p role="alert" className="text-red-600 dark:text-red-400">Sync error: {error}</p>}
    </div>
  );
};
