import type { Meta, StoryObj } from '@storybook/react';

import { withQueryData } from '../../../test/storybookQueryClient';
import { FirstSteps } from './FirstSteps';

const meta = {
  title: 'Features/FirstRun/FirstSteps',
  component: FirstSteps,
  decorators: [withQueryData()],
  args: { isAdmin: true, onAsk: (): boolean => true, onDone: () => undefined },
} satisfies Meta<typeof FirstSteps>;

export default meta;
type Story = StoryObj<typeof meta>;

/** The first step; the forms are the ones from Settings. */
export const ChooseAModel: Story = {};

/** Someone who is no admin cannot choose the model and is told so. */
export const NotAnAdmin: Story = { args: { isAdmin: false } };

/** The last step shows the question that goes to the main chat. */
export const FirstAnswer: Story = { args: { startAt: 3 } };

/** The chat could not take the question: press Ask Janus to see the notice. */
export const ChatNotConnected: Story = { args: { startAt: 3, onAsk: () => false } };
