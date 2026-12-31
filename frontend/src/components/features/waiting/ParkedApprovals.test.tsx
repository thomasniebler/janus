import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { ChatSessionContext, type ChatSessionValue } from '../../../contexts/chatSession';
import { waitingApi } from '../../../lib/waitingApi';
import { chatSession } from '../../../test/chatFixtures';
import type { ToolApprovalRequest, ToolCallRecord } from '../../../types';
import { ParkedApprovals } from './ParkedApprovals';
import { approvalItem, waitingList } from './waitingFixtures';

const ok = <T,>(data: T) => ({ data }) as never;

const renderIn = (session: Partial<ChatSessionValue>) => {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false, staleTime: Infinity } } });
  queryClient.setQueryData(['waiting'], waitingList([approvalItem]));
  // Still there after the failed answer, gone after the good one.
  vi.spyOn(waitingApi, 'list').mockResolvedValueOnce(ok(waitingList([approvalItem]))).mockResolvedValue(ok(waitingList([])));
  render(
    <QueryClientProvider client={queryClient}>
      <ChatSessionContext.Provider value={chatSession(session)}>
        <ParkedApprovals />
      </ChatSessionContext.Provider>
    </QueryClientProvider>
  );
};

describe('ParkedApprovals', () => {
  afterEach(() => vi.restoreAllMocks());

  it('keeps the card of a reply that went on, and answers it', async () => {
    const answer = vi.spyOn(waitingApi, 'answerApproval').mockRejectedValueOnce(new Error('offline')).mockResolvedValue(ok(undefined));
    renderIn({ activeConversationId: 30, messages: [] });
    const user = userEvent.setup();
    await user.click(screen.getByRole('button', { name: /^Approve/ }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Your answer could not be sent.');
    await user.click(screen.getByRole('button', { name: /^Approve/ }));
    expect(answer).toHaveBeenLastCalledWith(3, 'approve');
    await waitFor(() => expect(screen.queryByRole('button', { name: /^Approve/ })).not.toBeInTheDocument());
  });

  it('shows none in other chats, and none twice while the reply still waits', () => {
    renderIn({ activeConversationId: 99, messages: [] });
    expect(screen.queryByRole('button')).not.toBeInTheDocument();
    const request: ToolApprovalRequest = { ...approvalItem.approval!, args_truncated: false, timeout_seconds: 900 };
    const call: ToolCallRecord = {
      call_id: 'call-3', tool_id: 'mail.send', tool_name: 'send_email', phase: 'start', args: {}, args_truncated: false,
      result_preview: null, result_truncated: false, duration_ms: null, approvalRequest: request,
    };
    renderIn({ activeConversationId: 30, messages: [{ id: 1, role: 'assistant', content: '', toolCalls: [call] }] });
    expect(screen.queryByRole('button')).not.toBeInTheDocument();
  });
});
