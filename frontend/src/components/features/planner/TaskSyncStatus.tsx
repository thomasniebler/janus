import React from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { RefreshCw } from 'lucide-react';

import { plannerApi } from '../../../api';
import { formatServerDateTime } from '../../../lib/serverTime';
import type { TaskBackends } from '../../../lib/taskBackendsApi';
import { PLAN_QUERY_KEYS } from '../day/dayQueries';

/** Fetches everything right away, and shows it. */
const SyncNowButton: React.FC = () => {
  const queryClient = useQueryClient();
  const sync = useMutation({
    mutationFn: async () => (await plannerApi.syncNow()).data,
    onSuccess: () =>
      Promise.all([...PLAN_QUERY_KEYS, ['planner-accounts']].map((queryKey) => queryClient.invalidateQueries({ queryKey }))),
  });
  return (
    <>
      <button
        type="button"
        onClick={() => sync.mutate()}
        disabled={sync.isPending}
        className="inline-flex min-h-9 items-center gap-1 font-semibold underline underline-offset-2"
      >
        <RefreshCw size={13} className={sync.isPending ? 'animate-spin' : ''} aria-hidden="true" />
        Sync now
      </button>
      {sync.isError && (
        <span role="alert" className="text-red-600 dark:text-red-400">
          The sync failed. Please try again.
        </span>
      )}
    </>
  );
};

/** Where the tasks come from and when they were last fetched, or which connected service is left out. */
export const TaskSyncStatus: React.FC<{ backends: TaskBackends; canSync?: boolean }> = ({ backends, canSync = false }) => {
  if (backends.chosen === null) return null;
  if (backends.chosen === 'local') {
    const left = backends.options.filter((option) => option.id !== 'local' && option.access !== 'none');
    if (left.length === 0) return null;
    return <p>Your tasks live in Janus. {left.map((option) => option.label).join(' and ')} is not synced.</p>;
  }
  const label = backends.options.find((option) => option.id === backends.chosen)?.label;
  const fetched = formatServerDateTime(backends.last_sync_at, { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });
  return (
    <p className="flex flex-wrap items-center gap-x-3">
      <span>{fetched ? `Tasks from ${label}, synced ${fetched}` : `Tasks from ${label}, not synced yet`}</span>
      {canSync && <SyncNowButton />}
    </p>
  );
};
