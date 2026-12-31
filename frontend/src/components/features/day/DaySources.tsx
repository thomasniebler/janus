import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { RefreshCw } from 'lucide-react';
import { Link } from 'react-router-dom';

import { connectionsApi, plannerApi } from '../../../api';
import { formatServerDateTime } from '../../../lib/serverTime';
import { useTaskBackends } from '../../../lib/taskBackendsApi';
import type { PlannerAccount } from '../../../types';
import { TaskSyncStatus } from '../planner/TaskSyncStatus';
import { SyncProblem } from '../SyncProblem';
import { PLAN_QUERY_KEYS } from './dayQueries';
import { problemKey, readHiddenProblems, writeHiddenProblems } from './hiddenSyncProblems';

const SOURCES_PATH = '/settings?tab=connections&sub=calendar';
/** Their sync is told apart from that of the calendars, which runs less often. */
const TASK_PROVIDERS = ['google_tasks', 'microsoft_todo'];
const linkClass = 'underline underline-offset-2 hover:text-primary';

/** When the calendars last synced; the tasks count too as long as they have no line of their own. */
const lastSync = (all: PlannerAccount[], hasTaskLine: boolean): string | null => {
  const accounts = hasTaskLine ? all.filter(({ provider }) => !TASK_PROVIDERS.includes(provider)) : all;
  const latest = accounts.map((account) => account.last_sync_at).filter(Boolean).sort().at(-1);
  return formatServerDateTime(latest, { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });
};

/** One quiet line: which calendars feed the page, when they last synced, and what went wrong. */
export const DaySources: React.FC = () => {
  const queryClient = useQueryClient();
  const [requestFailed, setRequestFailed] = useState(false);
  const [hidden, setHidden] = useState(readHiddenProblems);
  const hide = (keys: string[]) => {
    writeHiddenProblems(keys);
    setHidden(keys);
  };
  const { data: accounts } = useQuery({
    queryKey: ['planner-accounts'],
    queryFn: async () => (await plannerApi.getAccounts()).data,
  });
  const { data: overview } = useQuery({
    queryKey: ['connections'],
    queryFn: async () => (await connectionsApi.getOverview()).data,
  });
  const { data: backends } = useTaskBackends();
  const sync = useMutation({
    mutationFn: async () => (await plannerApi.syncNow()).data,
    // Whoever asks for a sync wants to know how it went, so hidden problems show again.
    onMutate: () => {
      setRequestFailed(false);
      hide([]);
    },
    onSuccess: async () => {
      await Promise.all(
        [...PLAN_QUERY_KEYS, ['planner-accounts']].map((queryKey) => queryClient.invalidateQueries({ queryKey }))
      );
    },
    onError: () => setRequestFailed(true),
  });

  if (!accounts || !overview) return null;
  const names = [
    ...(overview.google.connected ? ['Google'] : []),
    ...(overview.microsoft.connected ? ['Outlook'] : []),
  ];
  if (names.length === 0 && accounts.length === 0) {
    const canConnect = overview.google.configured || overview.microsoft.configured;
    return (
      <p className="px-2 text-[13px] text-gray-500 dark:text-gray-400">
        Only your own events and tasks.
        {canConnect && <> <Link to={SOURCES_PATH} className={linkClass}>Connect a calendar</Link></>}
      </p>
    );
  }
  const synced = lastSync(accounts, Boolean(backends?.chosen));
  const problems = accounts.filter((account) => account.last_sync_error && !hidden.includes(problemKey(account)));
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
      {backends && <TaskSyncStatus backends={backends} />}
      {requestFailed && <SyncProblem message="The sync failed. Check the server log." />}
      {problems.map((account) => (
        <SyncProblem
          key={account.id}
          source={account.name}
          message={account.last_sync_error ?? ''}
          onDismiss={() => hide([...hidden, problemKey(account)])}
        />
      ))}
    </div>
  );
};
