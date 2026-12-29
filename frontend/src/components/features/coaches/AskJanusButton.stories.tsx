import type { Meta, StoryObj } from '@storybook/react';
import { MemoryRouter } from 'react-router-dom';
import { withChatSession } from '../../../test/storybookChatSession';
import { withFakeWebSocket, withQueryData } from '../../../test/storybookQueryClient';
import { AskJanusButton } from './AskJanusButton';

const meta = {
  title: 'Features/Coaches/AskJanusButton',
  component: AskJanusButton,
  decorators: [
    (Story) => (
      <MemoryRouter>
        <Story />
      </MemoryRouter>
    ),
    withChatSession(),
    withFakeWebSocket(),
    withQueryData(),
  ],
  args: { topic: 'Running, finish 10 km' },
} satisfies Meta<typeof AskJanusButton>;

export default meta;

type Story = StoryObj<typeof meta>;

export const Default: Story = {};
