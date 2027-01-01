import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';

import type { Email } from '../../types';
import { EmailList } from './EmailList';
import { groupByConversation } from './emailConversations';

vi.mock('./EmailPriorityActions', () => ({ EmailPriorityActions: () => null }));

const mail = (id: number, subject: string, conversation: string | null): Email => ({
  id, message_id: `<${id}@x>`, sender: 'ann@example.org', subject, snippet: '', priority: 'important',
  received_at: '2026-12-28T07:00:00Z', account_id: 1, conversation_key: conversation, topics: [],
});

const MAILS = [mail(1, 'Re: Lunch (newest)', 'a@x'), mail(2, 'Bill', null), mail(3, 'Re: Lunch', 'a@x'), mail(4, 'Other', null), mail(5, 'Lunch', 'a@x')];

describe('EmailList', () => {
  it('keeps a conversation where its newest mail stands and never joins mail without one', () => {
    expect(groupByConversation(MAILS).map((group) => group.map((email) => email.id))).toEqual([[1, 3, 5], [2], [4]]);
  });

  it('shows the earlier mails of a conversation on request', async () => {
    render(<MemoryRouter><EmailList emails={MAILS} /></MemoryRouter>);

    expect(screen.getByText('Re: Lunch (newest)')).toBeInTheDocument();
    expect(screen.queryByText('Lunch')).not.toBeInTheDocument();
    const toggle = screen.getByRole('button', { name: 'Show 2 more in this conversation' });
    expect(toggle).toHaveAttribute('aria-expanded', 'false');

    await userEvent.click(toggle);

    expect(screen.getByText('Lunch')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Hide 2 more in this conversation' })).toHaveAttribute('aria-expanded', 'true');
    expect(screen.getAllByRole('button', { name: /in this conversation/ })).toHaveLength(1);
  });
});
