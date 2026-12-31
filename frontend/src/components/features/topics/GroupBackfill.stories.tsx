import type { Meta, StoryObj } from '@storybook/react';
import { userEvent, within } from 'storybook/test';

import { topicLinksApi } from '../../../lib/topicLinksApi';
import { withApiOverride, withQueryData } from '../../../test/storybookQueryClient';
import { GroupBackfill } from './GroupBackfill';
import { aiGroup, ticketBackfill } from './topicFixtures';

const looked = async ({ canvasElement }: { canvasElement: HTMLElement }) => {
  await userEvent.click(within(canvasElement).getByRole('button', { name: 'Look for what fits' }));
};

const meta = {
  title: 'Features/Topics/GroupBackfill',
  component: GroupBackfill,
  args: { topic: aiGroup },
  decorators: [withQueryData()],
} satisfies Meta<typeof GroupBackfill>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Start: Story = {};

/** What fits, before anything changes. */
export const Found: Story = {
  decorators: [withApiOverride(topicLinksApi, 'previewBackfill', (async () => ({ data: ticketBackfill })) as never)],
  play: looked,
};

export const NothingFits: Story = {
  decorators: [withApiOverride(topicLinksApi, 'previewBackfill', (async () => ({ data: { mail_count: 0, topics: [] } })) as never)],
  play: looked,
};

export const Failed: Story = {
  decorators: [withApiOverride(topicLinksApi, 'previewBackfill', (() => Promise.reject(new Error('down'))) as never)],
  play: looked,
};
