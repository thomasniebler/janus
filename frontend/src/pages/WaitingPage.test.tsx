import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { memoryApi, plannerApi, triggerDefinitionApi } from '../api';
import {
  allItems, approvalItem, automationItem, conversationItem, mailItem, memoryItem, memoryQuestionItem, peerItem, questionItem, suggestionItem, vacationItem, waitingList,
} from '../components/features/waiting/waitingFixtures';
import { ChatSessionContext, type ChatSessionValue } from '../contexts/chatSession';
import { memoryProposalsApi } from '../lib/memoryProposalsApi';
import { questionApi } from '../lib/questionApi';
import { relevantMailApi } from '../lib/relevantMailApi';
import { vacationApi } from '../lib/vacationApi';
import { waitingApi, type WaitingItem } from '../lib/waitingApi';
import { chatSession } from '../test/chatFixtures';
import { runningCoach } from '../test/coachFixtures';
import WaitingPage from './WaitingPage';

vi.mock('../api', async (importOriginal) => {
  const { mockApiModule } = await import('../test/apiMock');
  return mockApiModule(importOriginal);
});

// Under `isolate: false` the real client would stay bound in other test files.
vi.mock('../lib/vacationApi', async (importOriginal) => {
  const { mockApiModule } = await import('../test/apiMock');
  return mockApiModule(importOriginal);
});

vi.mock('../lib/memoryProposalsApi', () => ({ memoryProposalsKey: ['memory-facts', 'proposals'], memoryProposalsApi: { list: vi.fn(), answer: vi.fn() } }));

const ok = <T,>(data: T) => ({ data }) as never;

const renderPage = (items: WaitingItem[] | null, session: Partial<ChatSessionValue> = {}) => {
  const list = vi.spyOn(waitingApi, 'list');
  if (items) list.mockResolvedValueOnce(ok(waitingList(items))).mockResolvedValue(ok(waitingList([])));
  else list.mockRejectedValue(new Error('offline'));
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  queryClient.setQueryDefaults(['coaches'], { staleTime: Infinity });
  queryClient.setQueryData(['coaches'], { coaches: [runningCoach], google_connected: false, drive_allowed: false });
  render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={['/waiting']}>
        <ChatSessionContext.Provider value={chatSession(session)}>
          <Routes>
            <Route path="/waiting" element={<WaitingPage />} />
            <Route path="/chat" element={<p>The chat</p>} />
          </Routes>
        </ChatSessionContext.Provider>
      </MemoryRouter>
    </QueryClientProvider>
  );
};

describe('WaitingPage', () => {
  beforeEach(() => vi.restoreAllMocks());
  afterEach(() => vi.restoreAllMocks());

  it('puts what blocks work first, counts both parts, and folds the housekeeping', async () => {
    renderPage(allItems);
    const blocking = await screen.findByRole('region', { name: 'I can’t go on without you' });
    expect(within(blocking).getByRole('heading', { level: 2 })).toHaveTextContent('2');
    expect(within(blocking).getAllByRole('heading', { level: 3 }).map((title) => title.textContent)).toEqual(['Send mail?', 'Which hotel should I book?']);
    const calm = screen.getByRole('region', { name: 'When you have a moment' });
    expect(within(calm).getAllByRole('heading', { level: 3 })).toHaveLength(7);
    expect(screen.getByText('4 possible duplicates, 1 wiki change. Not counted above.')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Look at 1 wiki change', hidden: true })).toHaveAttribute('href', '/memory?tab=topics');
  });

  it.each([
    ['approval', approvalItem, 'Send it', () => vi.spyOn(waitingApi, 'answerApproval'), [3, 'approve']],
    ['approval', approvalItem, 'Don’t send', () => vi.spyOn(waitingApi, 'answerApproval'), [3, 'deny']],
    ['question', questionItem, 'Hotel Sol', () => vi.spyOn(questionApi, 'answer'), [31, 'hotel', 1, { send: true }]],
    ['question', questionItem, 'Skip', () => vi.spyOn(questionApi, 'answer'), [31, 'hotel', null, { send: false }]],
    ['mail', mailItem, 'Skip', () => vi.spyOn(relevantMailApi, 'skip'), [5]],
    ['suggestion', suggestionItem(7, 'A'), 'No', () => vi.mocked(plannerApi.dismissSuggestion), [7]],
    ['conversation', conversationItem, 'Skip', () => vi.spyOn(questionApi, 'skip'), [9]],
    ['automation', automationItem, 'No', () => vi.mocked(triggerDefinitionApi.rejectProposal), [12]],
    ['vacation', vacationItem, 'No', () => vi.mocked(vacationApi.dismiss), [2]],
    ['old fact', memoryItem, 'Still true', () => vi.mocked(memoryApi.update), [14, { summary: 'Works at the harbour' }]],
    ['old fact', memoryItem, 'Forget it', () => vi.mocked(memoryApi.delete), [14]],
    ['unsure entry', memoryQuestionItem, 'Remember', () => vi.mocked(memoryProposalsApi.answer), [21, true]],
    ['unsure entry', memoryQuestionItem, 'Only this once', () => vi.mocked(memoryProposalsApi.answer), [21, false]],
  ] as const)('answers a %s in place: %#', async (_kind, item, button, spy, args) => {
    const send = spy() as ReturnType<typeof vi.fn>;
    send.mockReset().mockResolvedValue(ok(undefined));
    renderPage([item]);
    await userEvent.setup().click(await screen.findByRole('button', { name: button }));
    expect(send).toHaveBeenCalledWith(...args);
    expect(await screen.findByText(/^Nothing needs you\./)).toBeInTheDocument();
  });

  it('has the chat draft a reply, naming the mail by its number only', async () => {
    const sendText = vi.fn(() => true);
    renderPage([mailItem], { sendText });
    await userEvent.setup().click(await screen.findByRole('button', { name: 'Write a reply' }));
    expect(sendText).toHaveBeenCalledWith('Please draft a reply to email 5.');
    expect(await screen.findByText('The chat')).toBeInTheDocument();
  });

  it('leaves what another agent may know to its own page', async () => {
    renderPage([peerItem]);
    expect(await screen.findByRole('link', { name: 'Take a look' })).toHaveAttribute('href', '/settings?tab=connections');
    expect(screen.queryByRole('button')).not.toBeInTheDocument();
  });

  it('says so when an answer or the list does not work', async () => {
    vi.spyOn(waitingApi, 'answerApproval').mockRejectedValue(new Error('offline'));
    vi.spyOn(waitingApi, 'list').mockReset();
    renderPage([approvalItem]);
    vi.mocked(waitingApi.list).mockResolvedValue(ok(waitingList([approvalItem])));
    await userEvent.setup().click(await screen.findByRole('button', { name: 'Send it' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('That did not work. Please try again.');
    await waitFor(() => expect(screen.getByRole('button', { name: 'Send it' })).toBeEnabled());
  });

  it('reports a list that cannot be loaded', async () => {
    renderPage(null);
    expect(await screen.findByRole('alert')).toHaveTextContent('What waits for you could not be loaded.');
    expect(screen.queryByText(/^Nothing needs you/)).not.toBeInTheDocument();
  });
});
