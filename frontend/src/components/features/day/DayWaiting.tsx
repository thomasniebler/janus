import React from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';

import { relevantMailApi } from '../../../lib/relevantMailApi';
import { relevantMailQueryKey } from '../side-panel/relevantMail';
import { waitingMailApi } from '../../../lib/waitingMailApi';
import { DayWaitingCard } from './DayWaitingCard';

const WAITING_MAIL_KEY = ['emails', 'waiting'] as const;

/** Who waits for whom in the mail, with the two ways to take a line off the list. */
export const DayWaiting: React.FC = () => {
  const queryClient = useQueryClient();
  const waiting = useQuery({ queryKey: WAITING_MAIL_KEY, queryFn: async () => (await waitingMailApi.get()).data, refetchInterval: 60000 });
  const refresh = () => {
    void queryClient.invalidateQueries({ queryKey: WAITING_MAIL_KEY });
    void queryClient.invalidateQueries({ queryKey: relevantMailQueryKey });
  };
  const skip = useMutation({ mutationFn: (emailId: number) => relevantMailApi.skip(emailId), onSettled: refresh });
  const stopWaiting = useMutation({ mutationFn: (sentId: number) => waitingMailApi.stopWaiting(sentId), onSettled: refresh });
  return (
    <DayWaitingCard
      waiting={waiting.data}
      onSkip={skip.mutate}
      onStopWaiting={stopWaiting.mutate}
      disabled={skip.isPending || stopWaiting.isPending}
    />
  );
};
