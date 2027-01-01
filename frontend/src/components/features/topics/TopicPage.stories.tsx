import type { Meta, StoryObj } from '@storybook/react';
import { MemoryRouter } from 'react-router-dom';
import { fn } from 'storybook/test';

import { topicNotesQueryKey } from '../../../lib/topicNotesApi';
import { withQueryData } from '../../../test/storybookQueryClient';
import { TopicPage } from './TopicPage';
import { aiContents, aiGroup, emptyContents, homeOverview, kitchenContents, kitchenTopic } from './topicFixtures';
import { topicContentsQueryKey } from './topicLinks';

const seeded = (contents: typeof kitchenContents) => withQueryData((client) => {
    client.setQueryData(topicContentsQueryKey(kitchenTopic.id), contents);
    client.setQueryData(topicNotesQueryKey(kitchenTopic.id), []);
  });

const meta = {
  title: 'Features/Topics/TopicPage',
  component: TopicPage,
  args: { topic: kitchenTopic, overview: homeOverview, onOpenTopic: fn(), onOpenEntry: fn(), onOpenPage: fn(), onLeave: fn(), onUpdate: fn(), onDelete: fn() },
  decorators: [(Story) => <MemoryRouter>{Story()}</MemoryRouter>],
} satisfies Meta<typeof TopicPage>;

export default meta;
type Story = StoryObj<typeof meta>;

/** Threads, tasks, automations and mentions of one topic. */
export const Full: Story = { decorators: [seeded(kitchenContents)] };

export const NothingYet: Story = { decorators: [seeded(emptyContents)] };

/** A topic the user made: its title, description and keywords can be edited. */
export const Manual: Story = {
  args: { topic: { ...kitchenTopic, origin: 'manual', pinned: true, status: 'resolved' } },
  decorators: [seeded(emptyContents)],
};

/** A group with marker keywords: its description and keywords are optional. */
export const Group: Story = {
  args: { topic: aiGroup },
  decorators: [withQueryData((client) => client.setQueryData(topicContentsQueryKey(aiGroup.id), aiContents))],
};

/** A topic filed under a group names it. */
export const Subtopic: Story = {
  args: { topic: { ...kitchenTopic, parent_id: 5, parent: { id: 5, title: 'AI' } } },
  decorators: [seeded(emptyContents)],
};

export const NotFound: Story = { args: { topic: undefined, isError: true }, decorators: [seeded(emptyContents)] };
