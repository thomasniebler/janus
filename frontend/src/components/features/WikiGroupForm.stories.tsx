import type { Meta, StoryObj } from '@storybook/react';
import { expect, fn, userEvent, within } from 'storybook/test';
import { wikiApi } from '../../api';
import { neverResolving, withApiOverride, withQueryData } from '../../test/storybookQueryClient';
import { WikiGroupForm } from './WikiGroupForm';
import { treeDetail, treePages } from './wikiTreeFixtures';

const meta = {
  title: 'Features/WikiGroupForm',
  component: WikiGroupForm,
  args: { pages: treePages, onCreated: fn(), onCancel: fn() },
  decorators: [withQueryData()],
} satisfies Meta<typeof WikiGroupForm>;

export default meta;

type Story = StoryObj<typeof meta>;

/** Empty: a title is required before the group can be created. */
export const Empty: Story = {
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByRole('button', { name: 'Create group' })).toBeDisabled();
  },
};

/** No page exists yet: a group can still be made for the mail its keywords match. */
export const NoPages: Story = { args: { pages: [] } };

/** Pages picked through the filter; picked pages stay listed when the filter changes. */
export const PagesPicked: Story = {
  decorators: [withApiOverride(wikiApi, 'createGroup', () => neverResolving())],
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await userEvent.type(canvas.getByLabelText('Group title'), 'ETO Explorer');
    await userEvent.type(canvas.getByLabelText('Find pages to add'), 'ETO API');
    await userEvent.click(canvas.getByRole('checkbox', { name: 'ETO API' }));
    await userEvent.clear(canvas.getByLabelText('Find pages to add'));
    await userEvent.type(canvas.getByLabelText('Find pages to add'), 'UI');
    await expect(canvas.getByRole('checkbox', { name: 'ETO API' })).toBeChecked();
    await expect(canvas.getByRole('button', { name: 'Create group with 1 page' })).toBeEnabled();
  },
};

/** The server refused, e.g. because a topic with that title already exists. */
export const Refused: Story = {
  decorators: [
    withApiOverride(wikiApi, 'createGroup', () =>
      Promise.reject(Object.assign(new Error('422'), { isAxiosError: true, response: { data: { detail: 'A topic called "ETO Explorer" already exists' } } })),
    ),
  ],
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await userEvent.type(canvas.getByLabelText('Group title'), 'ETO Explorer');
    await userEvent.click(canvas.getByRole('button', { name: 'Create group' }));
    await expect(await canvas.findByRole('alert')).toHaveTextContent('already exists');
  },
};

/** Created: the new group page opens. */
export const Created: Story = {
  decorators: [withApiOverride(wikiApi, 'createGroup', async () => ({ data: { ...treeDetail, id: 9 } }) as never)],
  play: async ({ canvasElement, args }) => {
    const canvas = within(canvasElement);
    await userEvent.type(canvas.getByLabelText('Group title'), 'Explorer');
    await userEvent.click(canvas.getByRole('button', { name: 'Create group' }));
    await expect(args.onCreated).toHaveBeenCalledWith(9);
  },
};
