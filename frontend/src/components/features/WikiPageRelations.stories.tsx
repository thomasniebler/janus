import type { Meta, StoryObj } from '@storybook/react';
import { expect, fn, userEvent, within } from 'storybook/test';
import type { WikiPageDetail } from '../../types';
import { WikiBreadcrumb, WikiPageRelations } from './WikiPageRelations';

const page: WikiPageDetail = {
  id: 2,
  slug: 'eto-api',
  title: 'ETO API',
  subject_type: 'topic',
  subject_id: 2,
  parent_id: 1,
  user_edited: false,
  synthesized_at: null,
  updated_at: '2026-09-29T06:00:00Z',
  pending_proposals: 0,
  body: 'The API.',
  citations: [],
  proposals: [],
  revisions: [],
  ancestors: [{ id: 1, slug: 'eto-explorer', title: 'ETO Explorer', subject_type: 'topic' }],
  children: [{ id: 3, slug: 'eto-api-auth', title: 'ETO API auth', subject_type: 'topic' }],
  backlinks: [{ id: 4, slug: 'eto-ui', title: 'ETO UI', subject_type: 'topic' }],
};

const meta = {
  title: 'Features/WikiPageRelations',
  component: WikiPageRelations,
  args: { page, onOpenPage: fn() },
} satisfies Meta<typeof WikiPageRelations>;

export default meta;

type Story = StoryObj<typeof meta>;

/** Subpages, and the pages that link here. */
export const InTree: Story = {
  play: async ({ canvasElement, args }) => {
    const canvas = within(canvasElement);
    await userEvent.click(within(canvas.getByRole('list', { name: 'Linked from' })).getByRole('button', { name: 'ETO UI' }));
    await expect(args.onOpenPage).toHaveBeenCalledWith(4);
  },
};

/** A topic's page shows its subtopics itself. */
export const WithoutSubpages: Story = {
  args: { withSubpages: false },
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).queryByRole('list', { name: 'Subpages' })).toBeNull();
  },
};

/** The breadcrumb above the title. */
export const Breadcrumb: Story = {
  render: (args) => <WikiBreadcrumb {...args} />,
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByRole('navigation', { name: 'Parent pages' })).toHaveTextContent('ETO Explorer');
  },
};
