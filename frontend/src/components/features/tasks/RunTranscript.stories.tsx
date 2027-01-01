import type { Meta, StoryObj } from '@storybook/react';
import { expect, within } from 'storybook/test';
import { runTranscriptApi, runTranscriptQueryKey, type RunTranscript as Transcript } from '../../../lib/runTranscript';
import { taskRef, type RuntimeTaskDetail } from '../../../lib/runtimeTasks';
import { withApiOverride, withQueryData } from '../../../test/storybookQueryClient';
import { RunTranscript } from './RunTranscript';
import { completedTaskDetail, retriedTranscript, runningTaskDetail, runningTranscript } from './taskFixtures';

const seeded = (task: RuntimeTaskDetail, transcript: Transcript) =>
  withQueryData((queryClient) => {
    queryClient.setQueryData(runTranscriptQueryKey(taskRef(task)), transcript);
  });

const meta = {
  title: 'Features/Tasks/RunTranscript',
  component: RunTranscript,
  args: { task: runningTaskDetail },
} satisfies Meta<typeof RunTranscript>;

export default meta;

type Story = StoryObj<typeof meta>;

/** At work: two notes, a finished call and one that still runs. */
export const Running: Story = {
  decorators: [seeded(runningTaskDetail, runningTranscript)],
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByRole('button', { name: 'read_email, running' })).toBeInTheDocument();
  },
};

/** Just started: nothing written yet. */
export const Started: Story = { decorators: [seeded(runningTaskDetail, { entries: [] })] };

/** Over, after a first try that was cut off. */
export const Retried: Story = {
  args: { task: completedTaskDetail },
  decorators: [seeded(completedTaskDetail, retriedTranscript)],
};

export const Error: Story = {
  decorators: [
    withQueryData(),
    withApiOverride(runTranscriptApi, 'get', () => Promise.reject(new globalThis.Error('unavailable'))),
  ],
};
