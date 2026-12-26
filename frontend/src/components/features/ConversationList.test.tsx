import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { ConversationSummary } from '../../types';
import { chatThread, mainChat } from '../../test/chatFixtures';
import { ConversationList } from './ConversationList';

const conversation = (id: number, title: string, origin: 'user' | 'janus', unread = false): ConversationSummary => ({
  id,
  title,
  created_at: '2026-12-26T09:00:00Z',
  updated_at: '2026-12-26T09:00:00Z',
  origin,
  unread,
  activity: null,
});

const renderIt = (conversations: ConversationSummary[]) =>
  render(
    <ConversationList
      variant="fullPage"
      conversations={conversations}
      activeConversationId={null}
      deletingConversationId={null}
      displayTitle={(entry) => entry.title ?? ''}
      onSelect={vi.fn()}
      onDelete={vi.fn()}
    />
  );

describe('ConversationList', () => {
  beforeEach(() => window.localStorage.clear());

  it('folds what Janus started into one row, and remembers when it was opened', async () => {
    const list = [conversation(3, 'Parcel', 'janus', true), conversation(2, 'Mine', 'user'), conversation(1, 'Dentist', 'janus')];
    const { unmount } = renderIt(list);
    const row = screen.getByRole('button', { name: /From Janus/ });
    expect(row).toHaveTextContent('1 new');
    expect(screen.getByText('Mine')).toBeInTheDocument();
    expect(screen.queryByText('Parcel')).not.toBeInTheDocument();

    await userEvent.setup().click(row);
    expect(screen.getByText('Parcel')).toBeInTheDocument();
    expect(screen.getByText('Dentist')).toBeInTheDocument();
    unmount();
    renderIt(list);
    expect(screen.getByText('Parcel')).toBeInTheDocument();
  });

  it('has no such row while Janus started nothing', () => {
    renderIt([conversation(2, 'Mine', 'user')]);
    expect(screen.queryByTestId('section-fromJanus')).not.toBeInTheDocument();
  });

  it('lists the main chat first, then its open threads, and folds the rest away', async () => {
    renderIt([
      conversation(9, 'Old chat', 'user'),
      chatThread({ id: 3, title: 'Gift', state: 'done', done_at: '2026-12-26T10:00:00Z' }),
      chatThread({ id: 2, title: 'Trip', state: 'running', activity: 'running' }),
      mainChat,
    ]);
    expect(screen.getByRole('group', { name: 'Threads' })).toHaveTextContent('Trip');
    expect(screen.getByRole('group', { name: 'Threads' })).toHaveTextContent('Working…');
    expect(screen.queryByText('Gift')).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Delete chat Main chat' })).not.toBeInTheDocument();
    const [main, trip] = [screen.getByText('Main chat'), screen.getByText('Trip')];
    expect(main.compareDocumentPosition(trip) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();

    await userEvent.setup().click(screen.getByRole('button', { name: /^Done/ }));
    expect(screen.getByText('Gift')).toBeInTheDocument();
  });
});
