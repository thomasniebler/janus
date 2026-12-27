import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { ConversationSummary } from '../../types';
import { chatThread, mainChat } from '../../test/chatFixtures';
import { ConversationList } from './ConversationList';

const conversation = (id: number, title: string): ConversationSummary => ({
  id,
  title,
  created_at: '2026-12-26T09:00:00Z',
  updated_at: '2026-12-26T09:00:00Z',
  origin: 'user',
  unread: false,
  activity: null,
});

const renderIt = (conversations: ConversationSummary[]) =>
  render(
    <ConversationList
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

  it('lists what Janus opened with the other threads, and remembers an opened row', async () => {
    const list = [mainChat, chatThread({ id: 3, title: 'Parcel', origin: 'janus', unread: true }), conversation(2, 'Mine')];
    const { unmount } = renderIt(list);
    expect(screen.getByRole('group', { name: 'Threads' })).toHaveTextContent('ParcelNew');
    expect(screen.queryByText('Mine')).not.toBeInTheDocument();

    await userEvent.setup().click(screen.getByRole('button', { name: /Earlier chats/ }));
    expect(screen.getByText('Mine')).toBeInTheDocument();
    unmount();
    renderIt(list);
    expect(screen.getByText('Mine')).toBeInTheDocument();
  });

  it('lists the main chat first, then its open threads, and folds the rest away', async () => {
    renderIt([
      conversation(9, 'Old chat'),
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
