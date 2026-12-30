import type { Meta, StoryObj } from '@storybook/react';
import { MemoryRouter } from 'react-router-dom';

import { TASK_BACKENDS_KEY } from '../../../lib/taskBackendsApi';
import { withQueryData } from '../../../test/storybookQueryClient';
import { ReadOnlyTasksNotice } from './ReadOnlyTasksNotice';
import { taskBackends } from './taskBackendFixtures';

const meta = {
  title: 'Features/Planner/ReadOnlyTasksNotice',
  component: ReadOnlyTasksNotice,
  decorators: [
    withQueryData((client) => client.setQueryData(TASK_BACKENDS_KEY, taskBackends({}, 'read'))),
    (Story) => <MemoryRouter><Story /></MemoryRouter>,
  ],
} satisfies Meta<typeof ReadOnlyTasksNotice>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Shown: Story = {};
