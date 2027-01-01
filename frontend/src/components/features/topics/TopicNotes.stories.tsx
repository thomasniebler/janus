import type { Meta, StoryObj } from '@storybook/react';

import { topicNotesQueryKey } from '../../../lib/topicNotesApi';
import { withQueryData } from '../../../test/storybookQueryClient';
import { TopicNotes } from './TopicNotes';
import { tripNotes } from './topicFixtures';

const meta = { title: 'Features/Topics/TopicNotes', component: TopicNotes, args: { topicId: 1 } } satisfies Meta<typeof TopicNotes>;

export default meta;
type Story = StoryObj<typeof meta>;

/** One note from Janus, one from the user. */
export const Full: Story = { decorators: [withQueryData((client) => client.setQueryData(topicNotesQueryKey(1), tripNotes))] };

export const NothingYet: Story = { decorators: [withQueryData((client) => client.setQueryData(topicNotesQueryKey(1), []))] };
