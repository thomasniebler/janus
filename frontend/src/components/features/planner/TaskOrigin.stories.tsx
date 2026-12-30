import type { Meta, StoryObj } from '@storybook/react';

import { panelTask } from '../side-panel/panelFixtures';
import { TaskDetails } from './TaskOrigin';

const google = { backend: 'google', source_label: 'Google Tasks', list_name: 'Shopping' };

const meta = {
  title: 'Features/Planner/TaskOrigin',
  component: TaskDetails,
  args: { showOrigin: true, task: panelTask(1, 'Buy milk', { ...google, external_url: 'https://tasks.google.com/task/1' }) },
} satisfies Meta<typeof TaskDetails>;

export default meta;
type Story = StoryObj<typeof meta>;

export const InAList: Story = {};
export const WithNotes: Story = { args: { task: panelTask(1, 'Buy milk', { ...google, description: 'The one with 3.5 % fat, two bottles' }) } };
export const WithATopic: Story = { args: { showOrigin: false, task: panelTask(1, 'Choose the worktop', { topic: { id: 7, title: 'Kitchen renovation' } }) } };
export const OnlyInJanus: Story = { args: { task: panelTask(1, 'Buy milk', { backend: 'local' }) } };
