import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';

import { email, sentMail } from './dayFixtures';
import { daysSince } from '../../../lib/mailText';
import { DayWaitingCard } from './DayWaitingCard';

const NOW = new Date('2026-12-31T09:00:00Z');

const show = (waiting: Parameters<typeof DayWaitingCard>[0]['waiting'], handlers = { onSkip: vi.fn(), onStopWaiting: vi.fn() }) => {
  render(
    <MemoryRouter>
      <DayWaitingCard waiting={waiting} now={NOW} {...handlers} />
    </MemoryRouter>
  );
  return handlers;
};

describe('DayWaitingCard', () => {
  it('is absent while nobody waits', () => {
    const { container } = render(<DayWaitingCard waiting={{ for_me: [], for_them: [] }} onSkip={vi.fn()} onStopWaiting={vi.fn()} />);
    expect(container).toBeEmptyDOMElement();
  });

  it('lists the answers owed with a link to the mail and a way to skip', async () => {
    const { onSkip } = show({ for_me: [email(4, 'Dr. White <practice@example.org>', 'Your appointment')], for_them: [] });

    const owed = screen.getByRole('list', { name: 'You owe an answer' });
    expect(within(owed).getByRole('link', { name: /Your appointment/ })).toHaveAttribute('href', '/emails?email=4');
    expect(within(owed).getByText(/Dr. White/)).toBeInTheDocument();
    expect(screen.queryByRole('list', { name: 'No answer yet' })).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Skip Your appointment' }));
    expect(onSkip).toHaveBeenCalledWith(4);
  });

  it('says whom the user waits for, since when, and lets them stop waiting', async () => {
    const { onStopWaiting } = show({
      for_me: [],
      for_them: [sentMail(7, 'Quote for the roof', { recipients: 'roofer@example.org', snippet: 'Could you send the quote?' })],
    });

    const row = within(screen.getByRole('list', { name: 'No answer yet' })).getByRole('listitem');
    expect(row).toHaveTextContent('Quote for the roof');
    expect(row).toHaveTextContent('To roofer@example.org · 3 days ago');
    expect(row).toHaveTextContent('Could you send the quote?');
    await userEvent.click(screen.getByRole('button', { name: 'Stop waiting for Quote for the roof' }));
    expect(onStopWaiting).toHaveBeenCalledWith(7);
  });

  it('counts days from a stored time with or without a zone', () => {
    expect(daysSince('2026-12-28T08:00:00', NOW)).toBe('3 days');
    expect(daysSince('2026-12-30T08:00:00Z', NOW)).toBe('1 day');
    expect(daysSince('2026-12-31T08:30:00+00:00', NOW)).toBe('1 day');
  });
});
