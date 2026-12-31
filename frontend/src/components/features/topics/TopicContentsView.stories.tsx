import type { Meta, StoryObj } from '@storybook/react';
import { MemoryRouter } from 'react-router-dom';

import { withQueryData } from '../../../test/storybookQueryClient';
import { TopicContentsView } from './TopicContentsView';
import { aiContents, emptyContents, kitchenContents } from './topicFixtures';
import { topicContentsQueryKey } from './topicLinks';

const meta = {
  title: 'Features/Topics/TopicContentsView',
  component: TopicContentsView,
  args: { topicId: 1 },
  decorators: [(Story) => <MemoryRouter>{Story()}</MemoryRouter>],
} satisfies Meta<typeof TopicContentsView>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Full: Story = { decorators: [withQueryData((client) => client.setQueryData(topicContentsQueryKey(1), kitchenContents))] };

export const Empty: Story = { decorators: [withQueryData((client) => client.setQueryData(topicContentsQueryKey(1), emptyContents))] };

/** A group shows the topics under it and the mail it took. */
export const Group: Story = {
  args: { isGroup: true },
  decorators: [withQueryData((client) => client.setQueryData(topicContentsQueryKey(1), aiContents))],
};
