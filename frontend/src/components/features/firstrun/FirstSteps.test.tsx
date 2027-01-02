import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';

import { FirstSteps } from './FirstSteps';
import { FIRST_QUESTION } from './firstSteps';

vi.mock('../LLMConfig', () => ({ LLMConfig: () => <div>model form</div> }));
vi.mock('../AccountManager', () => ({ AccountManager: () => <div>mailbox form</div> }));
vi.mock('../ConnectionsConfig', () => ({ ConnectionsConfig: () => <div>calendar form</div> }));

const show = (props: Partial<React.ComponentProps<typeof FirstSteps>> = {}) => {
  const onAsk = vi.fn(() => true);
  const onDone = vi.fn();
  render(<FirstSteps isAdmin onAsk={onAsk} onDone={onDone} {...props} />);
  return { onAsk, onDone };
};

describe('FirstSteps', () => {
  it('walks model, mailbox and calendar, then asks the first question', async () => {
    const { onAsk, onDone } = show();

    expect(screen.getByRole('heading', { name: 'Step 1 of 4: Choose a model' })).toBeInTheDocument();
    expect(screen.getByText('model form')).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Next' }));
    expect(screen.getByText('mailbox form')).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Skip this step' }));
    expect(screen.getByText('calendar form')).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Next' }));
    expect(screen.getByText(FIRST_QUESTION)).toBeInTheDocument();

    await userEvent.click(screen.getByRole('button', { name: 'Ask Janus' }));

    expect(onAsk).toHaveBeenCalledWith(FIRST_QUESTION);
    expect(onDone).toHaveBeenCalledWith(true);
  });

  it('can be left at once, without a question', async () => {
    const { onAsk, onDone } = show();

    await userEvent.click(screen.getByRole('button', { name: 'Skip all and open the chat' }));

    expect(onAsk).not.toHaveBeenCalled();
    expect(onDone).toHaveBeenCalledWith(false);
  });

  it('goes back, and jumps to a step from the list', async () => {
    show();

    await userEvent.click(screen.getByRole('button', { name: /Connect a calendar/ }));
    expect(screen.getByText('calendar form')).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Back' }));
    expect(screen.getByText('mailbox form')).toBeInTheDocument();
  });

  it('says so when the chat cannot take the question, and still lets the user finish', async () => {
    const { onDone } = show({ onAsk: () => false });

    await userEvent.click(screen.getByRole('button', { name: /Your first answer/ }));
    await userEvent.click(screen.getByRole('button', { name: 'Ask Janus' }));

    expect(screen.getByRole('alert')).toHaveTextContent('the question was not sent');
    expect(onDone).not.toHaveBeenCalled();
    await userEvent.click(screen.getByRole('button', { name: 'Finish without asking' }));
    expect(onDone).toHaveBeenCalledWith(false);
  });

  it('tells someone who is no admin that the model is not theirs to choose', () => {
    show({ isAdmin: false });

    expect(screen.getByText('An admin of this Janus chooses the model. You can go on.')).toBeInTheDocument();
    expect(screen.queryByText('model form')).not.toBeInTheDocument();
  });
});
