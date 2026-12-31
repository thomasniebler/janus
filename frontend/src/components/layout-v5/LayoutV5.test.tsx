import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { stubMatchMedia } from '../../test/matchMedia';
import { describeShellNavBadge } from '../../test/shellNavBadge';
import type { User } from '../../types';
import { triggerProposalCountQueryKey } from '../features/triggers/triggerProposalCount';
import LayoutV5 from './LayoutV5';

vi.mock('../features/BriefingChat', () => ({
  BriefingChat: () => <div>Mock briefing chat</div>,
}));

vi.mock('../../api', async (importOriginal) => {
  const { mockApiModule } = await import('../../test/apiMock');
  return mockApiModule(importOriginal);
});

// The owl's mood reads vacation mode. Under `isolate: false`, loading `useVacation` here with the
// real client would leave it bound to that client and break Vacation.test.tsx.
vi.mock('../../lib/vacationApi', async (importOriginal) => {
  const { mockApiModule } = await import('../../test/apiMock');
  return mockApiModule(importOriginal);
});

const currentUser: User = { id: 1, username: 'janus-admin', is_admin: true, google_linked: false, ui_version: 'v5' };

const renderLayout = (path = '/memory') => {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false, staleTime: Infinity } } });
  queryClient.setQueryData(['waiting'], { items: [], tidying: [] });
  queryClient.setQueryData(['conversations'], []);
  queryClient.setQueryData(['dashboard', 'schedule'], []);
  queryClient.setQueryData(['dashboard', 'tasks'], []);
  queryClient.setQueryData(triggerProposalCountQueryKey, { open: 0 });
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={[path]}>
        <LayoutV5 currentUser={currentUser}>
          <h1>Page content</h1>
        </LayoutV5>
      </MemoryRouter>
    </QueryClientProvider>
  );
};

const chatColumn = () => screen.queryByRole('complementary', { name: 'Chat with Janus' });

describe('LayoutV5', () => {
  beforeEach(() => stubMatchMedia(true));
  afterEach(() => vi.unstubAllGlobals());

  it('keeps the owl: it looks over the top edge and says what it shows', () => {
    const { container } = renderLayout();
    expect(screen.getByRole('heading', { name: 'Page content' })).toBeInTheDocument();
    const band = screen.getByTestId('owl-band');
    expect(band.querySelector('[data-owl-mood]')).toBeInTheDocument();
    expect(band.querySelector('p')?.textContent).not.toBe('');
    expect(container.querySelectorAll('[data-owl-mood]')).toHaveLength(1);
  });

  it('marks the open page in both navigations and names who is signed in', () => {
    renderLayout();
    const navs = screen.getAllByRole('navigation', { name: 'Primary' });
    expect(navs).toHaveLength(2);
    for (const nav of navs) {
      expect(within(nav).getByRole('link', { name: /memory/i })).toHaveAttribute('aria-current', 'page');
      expect(within(nav).getByRole('link', { name: /settings/i })).not.toHaveAttribute('aria-current');
    }
    expect(screen.getByText('janus-admin')).toBeInTheDocument();
  });

  it('shows the chat as a column beside the page on a wide screen, and lets it be put away', async () => {
    renderLayout();
    const user = userEvent.setup();
    expect(within(chatColumn()!).getAllByText('Mock briefing chat')).toHaveLength(1);

    await user.click(screen.getByRole('button', { name: 'Hide the chat' }));
    expect(chatColumn()).not.toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Page content' })).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: 'Show the chat' }));
    expect(chatColumn()).toBeInTheDocument();
  });

  it('repeats no chat under the pages of a phone', () => {
    stubMatchMedia(false);
    renderLayout();
    expect(screen.queryByText('Mock briefing chat')).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /the chat/ })).not.toBeInTheDocument();
  });

  it('offers no second chat on /chat', () => {
    renderLayout('/chat');
    expect(screen.queryByText('Mock briefing chat')).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /the chat/ })).not.toBeInTheDocument();
  });

  it('logs the user out', async () => {
    const { authApi } = await import('../../api');
    renderLayout();
    await userEvent.setup().click(screen.getAllByRole('button', { name: 'Logout' })[0]);
    expect(authApi.logout).toHaveBeenCalled();
  });
});

describeShellNavBadge('LayoutV5', LayoutV5);
