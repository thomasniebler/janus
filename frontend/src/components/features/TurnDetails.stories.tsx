import type { Meta, StoryObj } from '@storybook/react';
import { expect, userEvent, within } from 'storybook/test';

import { ChatSessionContext, type ChatSessionValue } from '../../contexts/chatSession';
import { chatSession } from '../../test/chatFixtures';
import { TurnDetails } from './TurnDetails';
import { failedTurn } from './turnFixtures';

const meta: Meta<{ session: Partial<ChatSessionValue> }> = {
  title: 'Features/TurnDetails',
  args: { session: failedTurn },
  render: ({ session }) => (
    <ChatSessionContext.Provider value={chatSession(session)}>
      <div className="relative flex h-96 max-w-md items-start justify-end">
        <TurnDetails />
      </div>
    </ChatSessionContext.Provider>
  ),
};

export default meta;
type Story = StoryObj<{ session: Partial<ChatSessionValue> }>;

/** One small button; the dot tells that a step failed. */
export const Closed: Story = {};

/** The steps, the picked tools with the reason, and the withheld tools. */
export const Open: Story = {
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await userEvent.click(canvas.getByRole('button', { name: /This turn/ }));
    await expect(canvas.getByRole('region', { name: 'About this turn' })).toBeVisible();
  },
};

/** Nothing to tell: no button. */
export const NothingToTell: Story = { args: { session: { messages: [], toolSelection: null } } };
