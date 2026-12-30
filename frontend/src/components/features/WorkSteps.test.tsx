import { render, screen, within } from '@testing-library/react';
import { describe, expect, it } from 'vitest';

import { chatThread, workSteps } from '../../test/chatFixtures';
import { WorkStepsFold, WorkStepsPreview } from './WorkSteps';

const states = () => within(screen.getByRole('list', { name: 'Steps' })).getAllByRole('listitem').map((item) => item.dataset.state);

describe('the steps of a thread', () => {
  it('turns the current step only while Janus works on it', () => {
    const { rerender } = render(<WorkStepsPreview thread={chatThread({ state: 'running', work_steps: workSteps })} />);
    expect(states()).toEqual(['done', 'done', 'working', 'open']);
    expect(screen.getByText(workSteps.approach)).toBeInTheDocument();
    rerender(<WorkStepsPreview thread={chatThread({ state: 'open', work_steps: workSteps })} />);
    expect(states()).toEqual(['done', 'done', 'next', 'open']);
  });

  it('shrinks to one line when all is done, and to nothing for a closed thread or one without a list', () => {
    const finished = { ...workSteps, done: 4 };
    const { container, rerender } = render(<WorkStepsPreview thread={chatThread({ work_steps: finished })} />);
    expect(container).toHaveTextContent(/^All 4 steps done$/);
    rerender(<WorkStepsPreview thread={chatThread({ state: 'done', work_steps: workSteps })} />);
    expect(container).toBeEmptyDOMElement();
    rerender(<WorkStepsPreview thread={chatThread()} />);
    expect(container).toBeEmptyDOMElement();
  });

  it('names the current step in the head of the open thread', () => {
    render(<WorkStepsFold thread={chatThread({ state: 'running', work_steps: workSteps })} />);
    expect(screen.getByText('Step 3 of 4: Compare prices')).toBeInTheDocument();
  });
});
