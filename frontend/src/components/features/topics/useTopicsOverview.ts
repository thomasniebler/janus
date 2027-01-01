import axios from 'axios';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';

import { topicsOverviewApi, type GroupDecision, type TopicsOverview } from '../../../lib/topicsOverview';

export const topicsOverviewQueryKey = ['topics', 'overview'] as const;

/** Every query that shows a topic, a knowledge entry, or which belong together. */
const SHOWING = [['topics'], ['topic-detail'], ['topic-contents'], ['dashboard'], ['wiki-pages'], ['wiki-page'], ['suggestion-counts'], ['waiting']];

/** Topics and knowledge, and which belong together. */
export const useTopicsOverview = () =>
  useQuery<TopicsOverview>({ queryKey: topicsOverviewQueryKey, queryFn: async () => (await topicsOverviewApi.get()).data });

export type LinkChange =
  | { do: 'link' | 'unlink'; topicId: number; entryId: number }
  | { do: 'create'; topicId?: number; name: string }
  | { do: 'file'; topicId: number; parentId: number | null }
  | { do: 'delete'; entryId: number }
  | { do: 'decide'; decisions: GroupDecision[] }
  | { do: 'rename-group'; groupId: number; name: string }
  | { do: 'dissolve-group'; groupId: number }
  | { do: 'place'; entryId: number; group: string | null }
  | { do: 'put-away'; entryId: number };

const apply = async (change: LinkChange): Promise<void> => {
  switch (change.do) {
    case 'link':
      await topicsOverviewApi.link(change.topicId, change.entryId);
      return;
    case 'unlink':
      await topicsOverviewApi.unlink(change.topicId, change.entryId);
      return;
    case 'create':
      await topicsOverviewApi.createConcept(change.name, change.topicId);
      return;
    case 'file':
      await topicsOverviewApi.file(change.topicId, change.parentId);
      return;
    case 'delete':
      await topicsOverviewApi.deleteEntry(change.entryId);
      return;
    case 'decide':
      await topicsOverviewApi.decideGroups(change.decisions);
      return;
    case 'rename-group':
      await topicsOverviewApi.renameGroup(change.groupId, change.name);
      return;
    case 'dissolve-group':
      await topicsOverviewApi.dissolveGroup(change.groupId);
      return;
    case 'place':
      await topicsOverviewApi.place(change.entryId, { group: change.group, put_away: false });
      return;
    case 'put-away':
      await topicsOverviewApi.place(change.entryId, { group: null, put_away: true });
      return;
  }
};

/**
 * Links and unlinks, files topics, creates, groups and deletes entries. `onDone` runs before the lists are read again,
 * also when what asked for the change is gone by then.
 */
export const useLinkChange = (onDone?: () => void) => {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: apply,
    onSuccess: () => onDone?.(),
    onSettled: () => Promise.all(SHOWING.map((queryKey) => queryClient.invalidateQueries({ queryKey }))),
  });
};

/** The server's reason, or a plain sentence. */
export const changeError = (error: unknown): string => {
  const detail: unknown = axios.isAxiosError(error) ? error.response?.data?.detail : null;
  return typeof detail === 'string' ? detail : 'That did not work. Try again.';
};
