import type { Meta, StoryObj } from '@storybook/react';
import { expect, fn, userEvent, within } from 'storybook/test';

import { LinkChips } from './LinkChips';

const meta = {
  title: 'Features/Topics/LinkChips',
  component: LinkChips,
  args: {
    title: 'Belongs to this topic',
    empty: 'Link the concepts and people this is about.',
    addLabel: 'Link something',
    linked: [
      { key: 'entry:1', title: 'Heat pump X2', kind: 'Product' },
      { key: 'topic:2', title: 'Solar panels', kind: 'Topic' },
    ],
    options: [
      { key: 'entry:3', title: 'Travel insurance', kind: 'Concept', note: 'also in Trip to Lisbon' },
      { key: 'topic:4', title: 'Home insurance', kind: 'Topic' },
    ],
    onOpen: fn(),
    onPick: fn(),
    onRemove: fn(),
    onCreate: fn(),
  },
} satisfies Meta<typeof LinkChips>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Linked: Story = {};

export const NothingLinked: Story = { args: { linked: [] } };

/** The search finds what exists, and offers a new concept for a name nothing has. */
export const Searching: Story = {
  play: async ({ canvasElement, args }) => {
    const canvas = within(canvasElement);
    await userEvent.click(canvas.getByRole('button', { name: 'Link something' }));
    await userEvent.type(canvas.getByRole('textbox', { name: 'Link something' }), 'insu');
    await userEvent.click(canvas.getByRole('button', { name: /^Travel insurance/ }));
    await expect(args.onPick).toHaveBeenCalledWith('entry:3');
    await expect(canvas.getByRole('button', { name: /New concept/ })).toBeVisible();
  },
};

export const Failed: Story = { args: { error: 'That did not work. Try again.' } };
