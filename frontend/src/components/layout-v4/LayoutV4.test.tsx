import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { stubMatchMedia } from '../../test/matchMedia';
import { describeShellNavBadge } from '../../test/shellNavBadge';
import type { User } from '../../types';
import { questionItem } from '../features/waiting/waitingFixtures';
import { triggerProposalCountQueryKey } from '../features/triggers/triggerProposalCount';
import LayoutV4 from './LayoutV4';

vi.mock('../features/BriefingChat', () => ({
  BriefingChat: () => <div>Mock briefing chat<textarea aria-label="Mock composer" /></div>,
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

const currentUser: User = { id: 1, username: 'janus-admin', is_admin: true, google_linked: false, ui_version: 'v4' };

const renderLayout = (path = '/memory') => {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false, staleTime: Infinity } } });
  queryClient.setQueryData(['waiting'], { items: [questionItem], tidying: [] });
  queryClient.setQueryData(['conversations'], []);
  queryClient.setQueryData(['dashboard', 'schedule'], []);
  queryClient.setQueryData(['dashboard', 'tasks'], []);
  queryClient.setQueryData(triggerProposalCountQueryKey, { open: 2 });
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={[path]}>
        <LayoutV4 currentUser={currentUser}>
          <h1>Page content</h1>
        </LayoutV4>
      </MemoryRouter>
    </QueryClientProvider>
  );
};

const talk = () => screen.getByRole('button', { name: 'Talk to Janus' });

describe('LayoutV4', () => {
  beforeEach(() => stubMatchMedia(true));
  afterEach(() => vi.unstubAllGlobals());

  it('puts the page on a sheet the owl looks over, and says what the owl shows', () => {
    const { container } = renderLayout();
    expect(screen.getByRole('heading', { name: 'Page content' })).toBeInTheDocument();
    expect(container.querySelector('[data-owl-mood]')).toBeInTheDocument();
    expect(within(screen.getByRole('banner')).getByRole('link', { name: '1 thing needs you' })).toHaveAttribute('href', '/waiting');
  });

  it('leaves the owl to the home page', () => {
    const { container } = renderLayout('/now');
    expect(screen.queryByRole('banner')).not.toBeInTheDocument();
    expect(container.querySelector('[data-owl-mood]')).toBeNull();
  });

  it('opens the only chat view over a wide page and closes it again', async () => {
    stubMatchMedia(true);
    renderLayout();
    const user = userEvent.setup();
    expect(screen.queryByText('Mock briefing chat')).not.toBeInTheDocument();

    await user.click(talk());
    const panel = screen.getByRole('complementary', { name: 'Chat with Janus' });
    expect(within(panel).getAllByText('Mock briefing chat')).toHaveLength(1);
    expect(within(panel).getByLabelText('Mock composer')).toHaveFocus();
    // The page stays, so Janus still sees it.
    expect(screen.getByRole('heading', { name: 'Page content' })).toBeInTheDocument();

    await user.keyboard('{Escape}');
    expect(screen.queryByText('Mock briefing chat')).not.toBeInTheDocument();
    await user.click(talk());
    await user.click(screen.getByRole('button', { name: 'Close chat' }));
    expect(screen.queryByText('Mock briefing chat')).not.toBeInTheDocument();
  });

  it('leads from the home page to the full-screen chat on narrow screens, and leaves other pages free', async () => {
    stubMatchMedia(false);
    const { unmount } = renderLayout();
    expect(screen.queryByRole('button', { name: 'Talk to Janus' })).not.toBeInTheDocument();
    unmount();

    renderLayout('/now');
    await userEvent.setup().click(talk());
    // On /chat the page itself is the chat: no panel over it and nothing to open one.
    expect(screen.queryByText('Mock briefing chat')).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Talk to Janus' })).not.toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Chat' })).toHaveAttribute('aria-current', 'page');
  });

  it('offers no second chat on /chat', () => {
    renderLayout('/chat');
    expect(screen.queryByRole('button', { name: 'Talk to Janus' })).not.toBeInTheDocument();
    expect(screen.queryByText('Mock briefing chat')).not.toBeInTheDocument();
  });

  it('folds the last entries and their badge into More on narrow screens', async () => {
    stubMatchMedia(false);
    renderLayout();
    const user = userEvent.setup();
    const nav = within(screen.getByRole('navigation', { name: 'Primary' }));
    expect(nav.getByRole('link', { name: 'Nest' })).toHaveAttribute('aria-current', 'page');
    expect(nav.queryByRole('link', { name: /settings/i })).not.toBeInTheDocument();

    const more = nav.getByRole('button', { name: /more/i });
    expect(within(more).getByLabelText('2 suggested automations awaiting review')).toBeInTheDocument();
    await user.click(more);
    expect(nav.getByRole('link', { name: /settings/i })).toHaveAttribute('href', '/settings');
    expect(nav.getByRole('link', { name: /automations/i })).toHaveAttribute('href', '/automations');
    expect(nav.getByRole('button', { name: 'Logout' })).toBeInTheDocument();

    await user.keyboard('{Escape}');
    expect(nav.queryByRole('link', { name: /automations/i })).not.toBeInTheDocument();
  });

  it('logs the user out', async () => {
    const { authApi } = await import('../../api');
    renderLayout();
    await userEvent.setup().click(screen.getByRole('button', { name: 'Logout' }));
    expect(authApi.logout).toHaveBeenCalled();
  });
});

describeShellNavBadge('LayoutV4', LayoutV4);
