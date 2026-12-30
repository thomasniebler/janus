import type { Meta, StoryObj } from '@storybook/react';

import { chatThread, workSteps } from '../../test/chatFixtures';
import { WorkStepsFold, WorkStepsPreview } from './WorkSteps';

const meta: Meta<typeof WorkStepsPreview> = {
  title: 'Features/WorkSteps',
  component: WorkStepsPreview,
  args: { thread: chatThread({ state: 'running', work_steps: workSteps }) },
};

export default meta;
type Story = StoryObj<typeof WorkStepsPreview>;

export const Working: Story = {};

/** Nothing works there right now: the next step is marked, but does not turn. */
export const Resting: Story = { args: { thread: chatThread({ state: 'open', work_steps: workSteps }) } };

export const AllDone: Story = { args: { thread: chatThread({ work_steps: { ...workSteps, done: 4 } }) } };

/** In the head of an open thread. */
export const Folded: Story = { render: (args) => <WorkStepsFold {...args} /> };
