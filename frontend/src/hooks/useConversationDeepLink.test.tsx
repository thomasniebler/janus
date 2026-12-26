import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { renderHook, waitFor } from '@testing-library/react';
import type { ReactNode } from 'react';
import { MemoryRouter, useLocation } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';

import { ChatSessionContext } from '../contexts/chatSession';
import { chatSession, chatThread, mainChat } from '../test/chatFixtures';
import type { ConversationSummary } from '../types';
import { CONVERSATION_PARAM, useConversationDeepLink } from './useConversationDeepLink';

const setup = (url: string, { isRestoring = false, list = [mainChat] }: { isRestoring?: boolean; list?: ConversationSummary[] } = {}) => {
  const openConversation = vi.fn();
  const queryClient = new QueryClient({ defaultOptions: { queries: { staleTime: Infinity } } });
  queryClient.setQueryData(['conversations'], list);
  const wrapper = ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={[url]}>
        <ChatSessionContext.Provider value={chatSession({ isRestoring })}>{children}</ChatSessionContext.Provider>
      </MemoryRouter>
    </QueryClientProvider>
  );
  const view = renderHook(
    () => {
      useConversationDeepLink(openConversation);
      return useLocation();
    },
    { wrapper }
  );
  return { openConversation, view };
};

describe('useConversationDeepLink (JAN-204)', () => {
  it('opens the linked conversation and drops the parameter', async () => {
    const { openConversation, view } = setup(`/chat?${CONVERSATION_PARAM}=12&ui=v2`);
    await waitFor(() => expect(view.result.current.search).toBe('?ui=v2'));
    expect(openConversation).toHaveBeenCalledWith({ id: 12 });
  });

  it('says that a linked thread is one, so it opens beside the main chat', async () => {
    const thread = chatThread({ id: 12 });
    const { openConversation } = setup('/chat?conversation=12', { list: [mainChat, thread] });
    await waitFor(() => expect(openConversation).toHaveBeenCalledWith(thread));
  });

  it('ignores an invalid id', async () => {
    const { openConversation, view } = setup('/chat?conversation=abc');
    await waitFor(() => expect(view.result.current.search).toBe(''));
    expect(openConversation).not.toHaveBeenCalled();
  });

  it('waits until the last conversation has been restored', () => {
    const { openConversation, view } = setup('/chat?conversation=5', { isRestoring: true });
    expect(openConversation).not.toHaveBeenCalled();
    expect(view.result.current.search).toBe('?conversation=5');
  });

  it('does nothing without the parameter', () => {
    const { openConversation } = setup('/chat');
    expect(openConversation).not.toHaveBeenCalled();
  });
});
