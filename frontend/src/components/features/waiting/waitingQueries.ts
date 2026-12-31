import { useQuery } from '@tanstack/react-query';

import { waitingApi, waitingQueryKey, type WaitingItem } from '../../../lib/waitingApi';

/** Everything that waits for the user's answer: the owl's number, its question at home, and the page. */
export const useWaiting = () =>
  // Changes arrive over `/ws/changes`; questions of other agents do not.
  useQuery({ queryKey: waitingQueryKey, queryFn: async () => (await waitingApi.list()).data, refetchInterval: 30000 });

export const waitingItemKey = (item: WaitingItem): string => `${item.kind}-${item.id}`;
