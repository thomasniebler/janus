import { QueryClient, QueryClientProvider, useQuery } from '@tanstack/react-query';
import { act, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { questionApi } from '../../lib/questionApi';
import { threadApi } from '../../lib/threadApi';
import { chatThread, questionRow, threadReport } from '../../test/chatFixtures';
import type { ConversationSummary } from '../../types';
import { JanusPost } from './JanusPost';
import { conversationsQueryKey } from './janusConversations';

// The test files share their modules (`isolate: false`): the first to load the API must load the shared mock.
vi.mock('../../api', async (importOriginal) => {
  const { mockApiModule } = await import('../../test/apiMock');
  return mockApiModule(importOriginal);
});

let appear: () => void;
/** The server's conversation list. */
let listed: ConversationSummary[];

const Posts = ({ onOpen }: { onOpen: () => void }) => {
  const { data = [] } = useQuery({ queryKey: conversationsQueryKey, queryFn: async () => listed });
  return data.map(
    (thread) =>
      thread.report && (
        <JanusPost key={thread.id} thread={thread} report={thread.report} title={thread.title ?? ''} onOpen={onOpen} />
      )
  );
};

const renderPost = async (overrides: Partial<ConversationSummary>) => {
  const thread = chatThread({ id: 7, title: 'Electricity bill', origin: 'janus', unread: true, ...overrides });
  listed = [thread];
  const onOpen = vi.fn();
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <Posts onOpen={onOpen} />
    </QueryClientProvider>
  );
  await screen.findByRole('group', { name: 'Electricity bill' });
  return { onOpen, thread };
};

describe('JanusPost', () => {
  beforeEach(() => {
    // Spies, and a list of its own, not module mocks: the test files share their modules (`isolate: false`).
    vi.spyOn(questionApi, 'answer');
    vi.spyOn(questionApi, 'read');
    appear = () => {};
    vi.stubGlobal(
      'IntersectionObserver',
      class {
        constructor(callback: (entries: Array<{ isIntersecting: boolean }>) => void) {
          appear = () => callback([{ isIntersecting: true }]);
        }
        observe() {}
        disconnect() {
          appear = () => {};
        }
      }
    );
    vi.mocked(questionApi.read).mockResolvedValue({ data: undefined } as never);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  it('answers a question in the thread, without opening it', async () => {
    const { onOpen, thread } = await renderPost({ report: threadReport({ ui_blocks: [questionRow()] }) });
    const answered = questionRow({ answer: 'Yes, paid', answered_at: '2026-12-26T09:06:00Z' });
    vi.mocked(questionApi.answer).mockResolvedValue({ data: answered } as never);
    listed = [{ ...thread, unread: false, state: 'running', report: threadReport({ ui_blocks: [answered] }) }];

    act(appear);
    expect(questionApi.read).not.toHaveBeenCalled(); // it still waits for an answer
    await userEvent.setup().click(screen.getByRole('button', { name: 'Yes, paid' }));

    expect(questionApi.answer).toHaveBeenCalledWith(7, 'question-1', 0, { send: true });
    expect(await screen.findByText('Working…')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Skip' })).not.toBeInTheDocument();
    expect(screen.getByText('Yes, paid')).toBeInTheDocument();
    expect(onOpen).not.toHaveBeenCalled();
  });

  it('keeps the buttons when the answer did not get through', async () => {
    await renderPost({ report: threadReport({ ui_blocks: [questionRow()] }) });
    vi.mocked(questionApi.answer).mockRejectedValue(new Error('409'));
    await userEvent.setup().click(screen.getByRole('button', { name: 'Skip' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('That did not work');
    expect(screen.getByRole('button', { name: 'Yes, paid' })).toBeEnabled();
  });

  it('counts as read once it was on the screen', async () => {
    await renderPost({ report: threadReport() });
    expect(questionApi.read).not.toHaveBeenCalled();
    act(appear);
    await waitFor(() => expect(questionApi.read).toHaveBeenCalledWith(7));
    act(appear);
    expect(questionApi.read).toHaveBeenCalledTimes(1);
  });

  it('does not ask again and again when marking it read fails', async () => {
    vi.mocked(questionApi.read).mockRejectedValue(new Error('offline'));
    await renderPost({ report: threadReport() });
    act(appear);
    await waitFor(() => expect(questionApi.read).toHaveBeenCalledTimes(1));
    await act(() => new Promise((resolve) => window.setTimeout(resolve, 20)));
    act(appear);
    expect(questionApi.read).toHaveBeenCalledTimes(1);
  });

  it('takes no answer while the thread works, and leads to the rest of a long report', async () => {
    const { onOpen } = await renderPost({
      state: 'running',
      report: threadReport({ is_cut: true, ui_blocks: [questionRow()] }),
    });
    expect(screen.getByRole('button', { name: 'Yes, paid' })).toBeDisabled();
    await userEvent.setup().click(screen.getByRole('button', { name: 'Read the rest in the thread' }));
    expect(onOpen).toHaveBeenCalled();
  });

  it('says that Janus closed the thread by itself, and takes it back', async () => {
    const setDone = vi.spyOn(threadApi, 'setDone').mockResolvedValue({ data: undefined } as never);
    const { thread } = await renderPost({
      state: 'done',
      done_by_janus: true,
      todo: { id: 1, title: 'Pay the bill', done: true },
      report: threadReport(),
    });
    expect(screen.getByText('Thread done, task ticked off')).toBeInTheDocument();
    listed = [{ ...thread, state: 'open', done_by_janus: false }];
    await userEvent.setup().click(screen.getByRole('button', { name: 'Undo: Electricity bill is done' }));
    expect(setDone).toHaveBeenCalledWith(7, false);
    await waitFor(() => expect(screen.queryByText(/^Thread done/)).not.toBeInTheDocument());
  });
});
