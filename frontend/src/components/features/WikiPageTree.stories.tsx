import type { Meta, StoryObj } from '@storybook/react';
import { expect, fn, userEvent, within } from 'storybook/test';
import { WikiPageResults, WikiPageTree } from './WikiPageTree';
import { treePages } from './wikiTreeFixtures';

const meta = {
  title: 'Features/WikiPageTree',
  component: WikiPageTree,
  args: { pages: treePages, current: null, onPick: fn() },
} satisfies Meta<typeof WikiPageTree>;

export default meta;

type Story = StoryObj<typeof meta>;

/** Collapsed: only top-level pages show, with how many pages each holds. */
export const Collapsed: Story = {
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByRole('button', { name: /ETO Explorer \(2\)/ })).toBeInTheDocument();
    await expect(canvas.queryByRole('button', { name: /ETO UI/ })).toBeNull();
  },
};

/** The open page's branch starts expanded. */
export const OpenDeepPage: Story = {
  args: { current: 3 },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByRole('button', { name: /ETO API auth/ })).toHaveAttribute('aria-current', 'page');
  },
};

/** Expanding and collapsing a branch by hand. */
export const Toggle: Story = {
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await userEvent.click(canvas.getByRole('button', { name: 'Subpages of ETO Explorer' }));
    await expect(canvas.getByRole('list', { name: 'Under ETO Explorer' })).toHaveTextContent('ETO UI');
    await userEvent.click(canvas.getByRole('button', { name: 'Subpages of ETO Explorer' }));
    await expect(canvas.queryByRole('list', { name: 'Under ETO Explorer' })).toBeNull();
  },
};

/** Search results are a flat list, wherever the matches sit in the tree. */
export const SearchResults: Story = {
  render: (args) => <WikiPageResults {...args} pages={treePages.filter((page) => page.title.includes('API'))} />,
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getAllByRole('listitem')).toHaveLength(2);
  },
};
