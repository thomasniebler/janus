import type { Meta, StoryObj } from '@storybook/react';
import { expect, userEvent, within } from 'storybook/test';
import { pushApi, type PushPreferences } from '../../lib/pushApi';
import { withApiOverride, withQueryData } from '../../test/storybookQueryClient';
import { PushPreferencesForm } from './PushPreferencesForm';

const defaults: PushPreferences = {
  replies: true,
  questions: true,
  tasks: true,
  mail: true,
  remind: true,
  quiet_start_hour: 22,
  quiet_end_hour: 7,
  daily_limit: 30,
  timezone: 'Europe/Berlin',
};

const seed = (preferences: PushPreferences) =>
  withQueryData((queryClient) => queryClient.setQueryData(['push', 'preferences'], preferences));

const meta = {
  title: 'Features/PushPreferencesForm',
  component: PushPreferencesForm,
} satisfies Meta<typeof PushPreferencesForm>;

export default meta;

type Story = StoryObj<typeof meta>;

export const EverythingOn: Story = { decorators: [seed(defaults)] };

/** Only open questions, said once, at any time of the day. */
export const AlmostSilent: Story = {
  decorators: [
    seed({ ...defaults, replies: false, tasks: false, mail: false, remind: false, quiet_start_hour: 0, quiet_end_hour: 0 }),
  ],
};

export const SaveFailed: Story = {
  decorators: [
    seed(defaults),
    withApiOverride(pushApi, 'updatePreferences', () => Promise.reject(new Error('Network error'))),
  ],
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await userEvent.click(await canvas.findByRole('checkbox', { name: 'Important mail' }));
    await expect(await canvas.findByText('Could not save the change.')).toBeInTheDocument();
    await expect(canvas.getByRole('checkbox', { name: 'Important mail' })).toBeChecked();
  },
};

export const LoadFailed: Story = {
  decorators: [withQueryData(), withApiOverride(pushApi, 'preferences', () => Promise.reject(new Error('Network error')))],
};
