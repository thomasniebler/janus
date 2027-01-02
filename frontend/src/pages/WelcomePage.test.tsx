import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import WelcomePage from './WelcomePage';

const sendText = vi.fn(() => true);
const finishFirstRun = vi.fn();

vi.mock('../contexts/chatSession', () => ({ useChatSession: () => ({ sendText }) }));
vi.mock('../lib/firstRunApi', () => ({ finishFirstRun: () => finishFirstRun() }));
vi.mock('../api', () => ({
  authApi: { getMe: async () => ({ data: { id: 1, username: 'owner', is_admin: true, first_run_pending: true } }) },
}));
vi.mock('../components/features/LLMConfig', () => ({ LLMConfig: () => <div>model form</div> }));
vi.mock('../components/features/AccountManager', () => ({ AccountManager: () => <div>mailbox form</div> }));
vi.mock('../components/features/ConnectionsConfig', () => ({ ConnectionsConfig: () => <div>calendar form</div> }));

const show = () => {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={['/welcome']}>
        <Routes>
          <Route path="/welcome" element={<WelcomePage />} />
          <Route path="/chat" element={<div>the main chat</div>} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>
  );
  return client;
};

describe('WelcomePage', () => {
  beforeEach(() => {
    sendText.mockClear();
    finishFirstRun.mockReset();
  });

  it('leaving the steps clears the flag and opens the chat', async () => {
    finishFirstRun.mockResolvedValue({ id: 1, username: 'owner', is_admin: true, first_run_pending: false });
    const client = show();

    expect(await screen.findByText('model form')).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Skip all and open the chat' }));

    expect(await screen.findByText('the main chat')).toBeInTheDocument();
    expect(sendText).not.toHaveBeenCalled();
    expect(client.getQueryData(['me'])).toMatchObject({ first_run_pending: false });
  });

  it('stays and says so when that cannot be saved', async () => {
    finishFirstRun.mockRejectedValue(new Error('offline'));
    show();

    await userEvent.click(await screen.findByRole('button', { name: 'Skip all and open the chat' }));

    await waitFor(() => expect(screen.getByRole('alert')).toBeInTheDocument());
    expect(screen.queryByText('the main chat')).not.toBeInTheDocument();
  });
});
