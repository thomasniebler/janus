import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { act, renderHook, waitFor } from '@testing-library/react';
import type { ReactNode } from 'react';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import { ChatSessionContext, threadPaneStorageKey } from '../contexts/chatSession';
import { chatSession, chatThread, mainChat } from '../test/chatFixtures';
import type { ConversationSummary } from '../types';
import { useThreadPane } from './useThreadPane';

const thread = chatThread();
const old: ConversationSummary = { ...mainChat, id: 9, title: 'Old', is_main: false, state: null };

const setup = ({ hasRoom = true, active = mainChat.id, list = [mainChat, thread, old] } = {}) => {
  const selectConversation = vi.fn().mockResolvedValue(undefined);
  const queryClient = new QueryClient({ defaultOptions: { queries: { staleTime: Infinity } } });
  queryClient.setQueryData(['conversations'], list);
  const session = chatSession({ activeConversationId: active, selectConversation });
  const wrapper = ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={queryClient}>
      <ChatSessionContext.Provider value={session}>{children}</ChatSessionContext.Provider>
    </QueryClientProvider>
  );
  const view = renderHook(({ room }) => useThreadPane(room), { wrapper, initialProps: { room: hasRoom } });
  const open = (conversation: ConversationSummary) =>
    act(() => view.result.current.navigation.openConversation(conversation));
  const pane = () => view.result.current.navigation.paneThreadId;
  return { ...view, open, pane, selectConversation, queryClient };
};

beforeEach(() => window.sessionStorage.clear());

describe('useThreadPane', () => {
  it('opens a thread beside the main chat and keeps it across a reload', () => {
    const { open, pane, selectConversation, unmount } = setup();
    open(thread);
    expect(pane()).toBe(thread.id);
    expect(selectConversation).not.toHaveBeenCalled();
    unmount();
    expect(setup().pane()).toBe(thread.id);
  });

  it('brings the main chat back when a thread is opened from another chat', () => {
    const { open, selectConversation } = setup({ active: old.id });
    open(thread);
    expect(selectConversation).toHaveBeenCalledWith(mainChat.id);
  });

  it('gives the page to a chat outside the main chat, and closes the pane', () => {
    const { open, pane, selectConversation } = setup();
    open(thread);
    open(old);
    expect(selectConversation).toHaveBeenCalledWith(old.id);
    expect(pane()).toBeNull();
  });

  it('keeps the thread when the main chat itself is opened, until the user closes it', () => {
    const { open, pane, result } = setup();
    open(thread);
    open(mainChat);
    expect(pane()).toBe(thread.id);
    act(() => result.current.close());
    expect(pane()).toBeNull();
    expect(window.sessionStorage.getItem(threadPaneStorageKey(1))).toBeNull();
  });

  it('opens a thread in the chat view without room, also when the window gets narrow', async () => {
    const narrow = setup({ hasRoom: false });
    narrow.open(thread);
    expect(narrow.selectConversation).toHaveBeenCalledWith(thread.id);
    expect(narrow.pane()).toBeNull();
    narrow.unmount();

    const { open, pane, rerender, selectConversation } = setup();
    open(thread);
    rerender({ room: false });
    await waitFor(() => expect(selectConversation).toHaveBeenCalledWith(thread.id));
    expect(pane()).toBeNull();
  });

  it('closes when the thread was deleted', async () => {
    const { open, pane, queryClient } = setup();
    open(thread);
    act(() => void queryClient.setQueryData(['conversations'], [mainChat]));
    await waitFor(() => expect(pane()).toBeNull());
    expect(window.sessionStorage.getItem(threadPaneStorageKey(1))).toBeNull();
  });
});
