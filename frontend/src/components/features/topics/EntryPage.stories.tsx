import type { Meta, StoryObj } from '@storybook/react';
import { MemoryRouter } from 'react-router-dom';
import { fn } from 'storybook/test';

import { withQueryData } from '../../../test/storybookQueryClient';
import type { WikiPageDetail } from '../../../types';
import { EntryPage } from './EntryPage';
import { homeOverview } from './topicFixtures';

const page = (id: number, title: string, body: string): WikiPageDetail => ({
  id,
  slug: title.toLowerCase().replace(/ /g, '-'),
  title,
  subject_type: 'entity',
  subject_id: 1,
  parent_id: null,
  user_edited: false,
  synthesized_at: body ? '2026-12-30T06:00:00Z' : null,
  updated_at: '2026-12-30T06:00:00Z',
  pending_proposals: 0,
  body,
  citations: [],
  proposals: [],
  revisions: [],
  ancestors: [],
  children: [],
  backlinks: [],
});

const meta = {
  title: 'Features/Topics/EntryPage',
  component: EntryPage,
  args: { overview: homeOverview, open: { kind: 'entry', id: 93 }, onLeave: fn(), onOpenTopic: fn(), onOpenPage: fn() },
  decorators: [
    (Story) => <MemoryRouter>{Story()}</MemoryRouter>,
    withQueryData((client) => {
      for (const detail of [
        page(293, 'Travel insurance', 'Covers trips of up to 42 days.'),
        page(291, 'Energy saving', ''),
        page(294, 'Old notes', 'Written by hand.'),
      ])
        client.setQueryData(['wiki-page', detail.id], detail);
    }),
  ],
} satisfies Meta<typeof EntryPage>;

export default meta;
type Story = StoryObj<typeof meta>;

/** It came up in a finished topic and stays. */
export const Entry: Story = {};

/** Added by hand, no text and no source yet: it can be deleted. */
export const HandMade: Story = { args: { open: { kind: 'entry', id: 91 } } };

/** A page the user edited whose subject is gone. */
export const WithoutSubject: Story = { args: { open: { kind: 'page', id: 294 } } };

export const NotFound: Story = { args: { open: { kind: 'entry', id: 999 } } };
