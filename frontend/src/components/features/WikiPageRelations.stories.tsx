import type { Meta, StoryObj } from '@storybook/react';
import { expect, fn, userEvent, within } from 'storybook/test';
import { wikiApi } from '../../api';
import { withApiOverride, withQueryData } from '../../test/storybookQueryClient';
import { WikiBreadcrumb, WikiPageRelations } from './WikiPageRelations';
import { treeDetail, treePages } from './wikiTreeFixtures';

const meta = {
  title: 'Features/WikiPageRelations',
  component: WikiPageRelations,
  args: { page: treeDetail, onOpenPage: fn() },
  decorators: [withQueryData((client) => client.setQueryData(['wiki-pages', ''], treePages))],
} satisfies Meta<typeof WikiPageRelations>;

export default meta;

type Story = StoryObj<typeof meta>;

/** Filed under a group page, with subpages and a backlink; the page's own subtree is not offered as parent. */
export const InTree: Story = {
  play: async ({ canvasElement, args }) => {
    const canvas = within(canvasElement);
    const select = canvas.getByRole('combobox', { name: 'Filed under' });
    await expect(select).toHaveValue('1');
    await expect(within(select).queryByRole('option', { name: 'ETO API auth' })).toBeNull();
    await userEvent.click(within(canvas.getByRole('list', { name: 'Linked from' })).getByRole('button', { name: 'ETO UI' }));
    await expect(args.onOpenPage).toHaveBeenCalledWith(4);
  },
};

/** A top-level page with no subpages and no backlinks: only the placement control. */
export const TopLevel: Story = {
  args: { page: { ...treeDetail, parent_id: null, ancestors: [], children: [], backlinks: [] } },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByRole('combobox', { name: 'Filed under' })).toHaveValue('');
    await expect(canvas.queryByRole('list', { name: 'Subpages' })).toBeNull();
  },
};

/** A refused move (a cycle the list could not know about) shows the reason. */
export const MoveRefused: Story = {
  decorators: [
    withApiOverride(wikiApi, 'movePage', () =>
      Promise.reject(Object.assign(new Error('422'), { isAxiosError: true, response: { data: { detail: 'A page or topic cannot be moved under itself or one of its subpages' } } })),
    ),
  ],
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await userEvent.selectOptions(canvas.getByRole('combobox', { name: 'Filed under' }), '5');
    await expect(await canvas.findByRole('alert')).toHaveTextContent('cannot be moved under itself');
  },
};

/** The breadcrumb above the title. */
export const Breadcrumb: Story = {
  render: (args) => <WikiBreadcrumb {...args} />,
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByRole('navigation', { name: 'Parent pages' })).toHaveTextContent('ETO Explorer');
  },
};
