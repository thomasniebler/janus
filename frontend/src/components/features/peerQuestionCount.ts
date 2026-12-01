import { useQuery } from '@tanstack/react-query';
import { a2aPeersApi } from '../../a2aPeersApi';

/**
 * Peer questions that wait for the owner's approval. Kept in its own module, like the trigger proposal count,
 * because every shell imports it for the Settings badge.
 */
export const waitingPeerQuestionsQueryKey = ['a2a-peer-questions', 'waiting'] as const;

/** How many peer questions wait for approval; 0 while loading or on error. */
export const useWaitingPeerQuestionCount = (): number => {
  const { data } = useQuery({
    queryKey: waitingPeerQuestionsQueryKey,
    queryFn: async () => (await a2aPeersApi.questions('awaiting_approval')).data.length,
    refetchInterval: 30000,
  });
  return data ?? 0;
};

/** Spoken label for the waiting-question count. */
export const peerQuestionBadgeLabel = (count: number): string =>
  `${count} question${count === 1 ? '' : 's'} from peers awaiting your approval`;
