import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it } from 'vitest';

import { ChatSessionContext, type ChatSessionValue } from '../../contexts/chatSession';
import { chatSession } from '../../test/chatFixtures';
import { TurnDetails } from './TurnDetails';
import { failedTurn, turnSources } from './turnFixtures';
import { TurnTimelineDockContext } from './turnTimelineDock';

const view = (session: Partial<ChatSessionValue>, isDocked = false) => (
  <ChatSessionContext.Provider value={chatSession(session)}>
    <TurnTimelineDockContext.Provider value={isDocked}>
      <TurnDetails />
      <p>Elsewhere</p>
    </TurnTimelineDockContext.Provider>
  </ChatSessionContext.Provider>
);

const button = () => screen.getByRole('button', { name: /This turn/ });

describe('TurnDetails', () => {
  it('shows no button while there is nothing to tell', () => {
    render(view({ messages: [{ role: 'assistant', content: 'Hi' }], toolSelection: null }));
    expect(screen.queryByRole('button')).not.toBeInTheDocument();
  });

  it('keeps everything behind the button, which still announces the step and marks a failure', async () => {
    const user = userEvent.setup();
    render(view(failedTurn));
    expect(button()).toHaveAttribute('aria-expanded', 'false');
    expect(screen.getByRole('status')).toHaveTextContent('Turn timeline: 1 step · step 1 failed');
    expect(screen.getByTestId('turn-failed-dot')).toBeInTheDocument();
    expect(screen.queryByText(/Tools (picked|unavailable)/)).not.toBeInTheDocument();

    await user.click(button());
    const details = screen.getByRole('region', { name: 'About this turn' });
    expect(details).toHaveTextContent('Tools picked for this message (2 of 36): core, mail');
    expect(details).toHaveTextContent('Tools unavailable this turn: github (missing capability)');
    expect(screen.getByTestId('turn-timeline-step')).toHaveTextContent('failed');
  });

  it('closes on Escape and on a press elsewhere', async () => {
    const user = userEvent.setup();
    render(view(failedTurn));
    await user.click(button());
    await user.keyboard('{Escape}');
    expect(screen.queryByRole('region')).not.toBeInTheDocument();

    await user.click(button());
    await user.click(screen.getByText('Elsewhere'));
    expect(screen.queryByRole('region')).not.toBeInTheDocument();
  });

  it('leaves the steps out where the sidebar shows them', async () => {
    const user = userEvent.setup();
    render(view(failedTurn, true));
    expect(screen.queryByTestId('turn-failed-dot')).not.toBeInTheDocument();
    await user.click(button());
    expect(screen.queryByTestId('turn-timeline')).not.toBeInTheDocument();
    expect(screen.getByRole('note', { name: 'Tool selection' })).toBeInTheDocument();
  });

  it('shows what the reply looked up, also when that is all there is to tell', async () => {
    const selection = { task_id: 't', step_id: 's', tools: [], denied: [], sources: turnSources };
    render(<MemoryRouter>{view({ messages: [{ role: 'assistant', content: 'You work at the harbour.' }], toolSelection: selection })}</MemoryRouter>);
    await userEvent.setup().click(button());
    expect(screen.getByRole('region', { name: 'About this turn' })).toHaveTextContent('Facts I looked up in my memory');
    expect(screen.getByRole('link', { name: 'Open the original: Heating repaired' })).toBeInTheDocument();
  });
});
