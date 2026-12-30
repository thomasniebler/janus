import type { Meta, StoryObj } from '@storybook/react';
import { expect, userEvent, within } from 'storybook/test';

import { TASK_BACKENDS_KEY, type TaskBackends } from '../../../lib/taskBackendsApi';
import { withQueryData } from '../../../test/storybookQueryClient';
import { TaskHomeCard } from './TaskHomeCard';
import { taskBackends } from './taskBackendFixtures';

const shown = (backends: TaskBackends) => ({ decorators: [withQueryData((client) => client.setQueryData(TASK_BACKENDS_KEY, backends))] });

const meta = { title: 'Features/Planner/TaskHomeCard', component: TaskHomeCard } satisfies Meta<typeof TaskHomeCard>;

export default meta;
type Story = StoryObj<typeof meta>;

export const NotChosen: Story = shown(taskBackends());
/** The sign-in allows reading only, so the changes have to be allowed first. */
export const ReadOnly: Story = shown(taskBackends({}, 'read'));
export const NotConnected: Story = shown(taskBackends({}, 'none'));
export const ChosenWithTasksLeftBehind: Story = shown(taskBackends({ chosen: 'google' }));
export const Sending: Story = shown(taskBackends({ chosen: 'google', unsent: 4 }));
export const Failed: Story = shown(taskBackends({ chosen: 'google', unsent: 4, error: 'Google Tasks could not be reached.' }));

/** Picking a place while tasks are elsewhere asks whether to take them along. */
export const AsksToMove: Story = {
  ...shown(taskBackends()),
  play: async ({ canvasElement }) => {
    await userEvent.click(within(canvasElement).getByRole('radio', { name: /Google Tasks/ }));
    await expect(within(document.body).getByRole('button', { name: 'Move 3 tasks' })).toBeVisible();
  },
};
