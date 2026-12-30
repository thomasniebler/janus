import type { Meta, StoryObj } from '@storybook/react';
import { expect, userEvent, within } from 'storybook/test';

import { withQueryData } from '../../../test/storybookQueryClient';
import { HistoryTimelineSwitch } from './HistoryTimelineSwitch';
import { historySettingsKey } from './timelineLayout';

const meta: Meta<typeof HistoryTimelineSwitch> = {
  title: 'Features/HistoryTimelineSwitch',
  component: HistoryTimelineSwitch,
};

export default meta;
type Story = StoryObj<typeof HistoryTimelineSwitch>;

/** Off until the user switches it on. */
export const Off: Story = {
  decorators: [withQueryData((queryClient) => queryClient.setQueryData(historySettingsKey, { enabled: false }))],
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByRole('checkbox', { name: /Show the History page/ })).not.toBeChecked();
    await userEvent.click(canvas.getByRole('button', { name: 'About the History page' }));
  },
};

export const On: Story = {
  decorators: [withQueryData((queryClient) => queryClient.setQueryData(historySettingsKey, { enabled: true }))],
};
