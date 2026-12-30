import type { Meta, StoryObj } from '@storybook/react';
import { MemoryRouter } from 'react-router-dom';
import { userEvent, within } from 'storybook/test';

import { withQueryData } from '../../../test/storybookQueryClient';
import { TopicChip } from './TopicChip';
import { kitchenTopic } from './topicFixtures';

const meta = {
  title: 'Features/Topics/TopicChip',
  component: TopicChip,
  args: { topic: { id: 1, title: 'Kitchen renovation' }, item: { kind: 'thread', id: 11 } },
  decorators: [
    (Story) => <MemoryRouter>{Story()}</MemoryRouter>,
    withQueryData((client) => client.setQueryData(['topics', 'choices'], [kitchenTopic, { ...kitchenTopic, id: 2, title: 'Garden' }])),
  ],
} satisfies Meta<typeof TopicChip>;

export default meta;
type Story = StoryObj<typeof meta>;

export const WithTopic: Story = {};

/** A run takes its topic from its automation or chat, so it only links to it. */
export const LinkOnly: Story = { args: { item: undefined } };

export const NoTopicYet: Story = { args: { topic: null } };

export const Choosing: Story = {
  play: async ({ canvasElement }) => {
    await userEvent.click(within(canvasElement).getByRole('button', { name: /change the topic/i }));
  },
};
