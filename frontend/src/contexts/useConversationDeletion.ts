import { useCallback } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';

import { conversationApi } from '../api';

interface DeletionOptions {
  activeConversationId: number | null;
  closeActive: () => void;
  selectConversation: (conversationId: number) => Promise<void>;
  onError: (message: string) => void;
}

const openMainChat = async (selectConversation: DeletionOptions['selectConversation']) => {
  try {
    await selectConversation((await conversationApi.main()).data.id);
  } catch {
    // Unreachable backend: the empty chat stays, and its socket reports it.
  }
};

/** Deletes conversations; when it is the open one, the main chat takes its place. */
export const useConversationDeletion = ({
  activeConversationId,
  closeActive,
  selectConversation,
  onError,
}: DeletionOptions) => {
  const queryClient = useQueryClient();
  const { mutate, isPending, variables } = useMutation({
    mutationFn: (conversationId: number) => conversationApi.delete(conversationId),
    onError: () => onError('Failed to delete chat. Please try again.'),
    onSettled: () => queryClient.invalidateQueries({ queryKey: ['conversations'] }),
  });

  const deleteConversation = useCallback(
    (conversationId: number) => {
      if (activeConversationId === conversationId) {
        closeActive();
        void openMainChat(selectConversation);
      }
      mutate(conversationId);
    },
    [activeConversationId, closeActive, mutate, selectConversation]
  );

  return { deleteConversation, deletingConversationId: isPending ? (variables ?? null) : null };
};
