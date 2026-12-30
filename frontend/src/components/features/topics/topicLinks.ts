import { useMutation, useQueryClient } from '@tanstack/react-query';

import { topicLinksApi, type TopicLink } from '../../../lib/topicLinksApi';

export const topicContentsQueryKey = (topicId: number) => ['topic-contents', topicId] as const;

/** The page of a topic. */
export const topicPath = (topicId: number): string => `/memory?tab=topics&topic=${topicId}`;

/** Every query that shows which topic something belongs to. */
const LINKED_VIEWS = [['topic-contents'], ['planner'], ['conversations'], ['trigger-definitions'], ['runtime-task'], ['artifacts']];

/** Puts a thread, a task, an automation or an artifact under a topic, or takes it out. */
export const useSetTopic = () => {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (link: TopicLink) => (await topicLinksApi.set(link)).data,
    onSettled: () => Promise.all(LINKED_VIEWS.map((queryKey) => queryClient.invalidateQueries({ queryKey }))),
  });
};
