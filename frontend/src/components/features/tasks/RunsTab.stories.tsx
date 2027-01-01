import type { Meta, StoryObj } from '@storybook/react';
import { MemoryRouter } from 'react-router-dom';
import { expect, within } from 'storybook/test';
import { runTranscriptQueryKey } from '../../../lib/runTranscript';
import { taskDetailPath, taskDetailQueryKey, taskListQueryKey, taskRef } from '../../../lib/runtimeTasks';
import { withQueryData } from '../../../test/storybookQueryClient';
import { RunsTab } from './RunsTab';
import { TASKS_PAGE_SIZE } from './TaskList';
import { completedTaskDetail, retriedTranscript, taskPage, taskSummarySample } from './taskFixtures';

const at = (url: string) => (Story: React.ComponentType) => (
  <MemoryRouter initialEntries={[url]}>
    <Story />
  </MemoryRouter>
);

const meta = {
  title: 'Features/Tasks/RunsTab',
  component: RunsTab,
  decorators: [
    withQueryData((queryClient) => {
      queryClient.setQueryData(taskListQueryKey({ limit: TASKS_PAGE_SIZE, offset: 0 }), taskPage(taskSummarySample));
      queryClient.setQueryData(taskDetailQueryKey(taskRef(completedTaskDetail)), completedTaskDetail);
      queryClient.setQueryData(runTranscriptQueryKey(taskRef(completedTaskDetail)), retriedTranscript);
    }),
  ],
} satisfies Meta<typeof RunsTab>;

export default meta;

type Story = StoryObj<typeof meta>;

/** Nothing picked yet: the list, and a hint beside it. */
export const NothingSelected: Story = {
  decorators: [at('/automations?tab=runs')],
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByText(/Select a run to see its steps/)).toBeInTheDocument();
  },
};

/** The run named in the URL is open beside the list. */
export const RunOpen: Story = {
  decorators: [at(taskDetailPath(taskRef(completedTaskDetail)))],
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByTestId('task-detail')).toBeInTheDocument();
  },
};
