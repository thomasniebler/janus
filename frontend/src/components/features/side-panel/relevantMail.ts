import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';

import { relevantMailApi } from '../../../lib/relevantMailApi';

export const relevantMailQueryKey = ['relevant-mail'] as const;

/** The mail that waits for an answer and the important rest; refreshed when mail comes in. */
export const useRelevantMail = () =>
  useQuery({ queryKey: relevantMailQueryKey, queryFn: async () => (await relevantMailApi.get()).data, refetchInterval: 60_000 });

export const useSkipMail = () => {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (emailId: number) => relevantMailApi.skip(emailId),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: relevantMailQueryKey }),
  });
};
