import type { Meta, StoryObj } from '@storybook/react';
import { expect, fn, screen, userEvent } from 'storybook/test';

import { linearApi } from '../../api';
import { withApiOverride, withQueryData } from '../../test/storybookQueryClient';
import { SubmitIdeaDialog } from './SubmitIdeaDialog';

const meta: Meta<typeof SubmitIdeaDialog> = {
  title: 'Features/SubmitIdeaDialog',
  component: SubmitIdeaDialog,
  args: { initialBody: 'A weekly summary of unread newsletters.', onClose: fn() },
  decorators: [withQueryData()],
};

export default meta;
type Story = StoryObj<typeof SubmitIdeaDialog>;

const submit: Story['play'] = async () => {
  await userEvent.type(screen.getByLabelText(/Issue title/), 'Newsletter summary');
  await userEvent.click(screen.getByRole('button', { name: 'Create Issue' }));
};

export const Open: Story = {
  play: async () => {
    await expect(screen.getByRole('button', { name: 'Create Issue' })).toBeDisabled();
  },
};

export const Created: Story = {
  decorators: [
    withApiOverride(
      linearApi,
      'createIssue',
      (async () => ({
        data: { id: 'i-1', title: 'Newsletter summary', url: 'https://linear.example/i-1' },
      })) as unknown as typeof linearApi.createIssue
    ),
  ],
  play: submit,
};

export const Failed: Story = {
  decorators: [withApiOverride(linearApi, 'createIssue', () => Promise.reject(new Error('offline')))],
  play: submit,
};
