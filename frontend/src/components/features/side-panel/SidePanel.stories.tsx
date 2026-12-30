import type { Meta, StoryObj } from '@storybook/react';
import { MemoryRouter } from 'react-router-dom';
import { expect, userEvent, within } from 'storybook/test';

import { chatThread, withStillChat } from '../../../test/chatFixtures';
import { withQueryData } from '../../../test/storybookQueryClient';
import { comparisonContent, comparisonDetail } from '../artifacts/artifactFixtures';
import { artifactQueryKey, artifactVersionQueryKey } from '../artifacts/artifactWords';
import type { TaskChange } from './panelTasks';
import { SidePanel, SidePanelFold, SidePanelOverlay } from './SidePanel';
import { panelTask, relevantMail } from './panelFixtures';
import { SidePanelContext, type SidePanelValue } from './sidePanel';

const tomorrow = new Date(Date.now() + 24 * 60 * 60 * 1000).toISOString();
const slides = panelTask(1, 'Slides for the team meeting', { due_at: tomorrow });
const tasks = [slides, panelTask(2, 'Collect receipts', { due_at: tomorrow, parent_task_id: 1 }), panelTask(3, 'Store the winter tyres')];
const changes = new Map<number, TaskChange>([
  [1, { label: 'Moved from today', before: slides }],
  [3, { label: 'New' }],
]);

/** Threads that work on tasks 3 (waits for an approval) and 4 (its task is ticked off meanwhile). */
const linkedThreads = [
  chatThread({ id: 5, state: 'approval', todo: { id: 3, title: 'Store the winter tyres', done: false } }),
  chatThread({ id: 6, state: 'running', todo: { id: 4, title: 'Book Vienna', done: true }, close_asked: true }),
];

const Shown = (value: Partial<SidePanelValue>) => (
  <SidePanelContext.Provider
    value={{
      tab: 'tasks', isOpen: true, isBeside: true, open: () => {}, artifactId: null, openArtifact: () => {}, close: () => {}, adopt: () => {},
      tasks, tasksState: 'ready', changes: new Map(), ...value,
    }}
  >
    <div className="relative h-[32rem] w-80">
      {value.isBeside === false ? (
        <>
          <SidePanelOverlay />
          <SidePanelFold />
        </>
      ) : (
        <SidePanel className="h-full" />
      )}
    </div>
  </SidePanelContext.Provider>
);

const meta = {
  title: 'Features/SidePanel',
  component: Shown,
  decorators: [
    (Story) => (
      <MemoryRouter>
        <Story />
      </MemoryRouter>
    ),
    withStillChat(),
    withQueryData((queryClient) => {
      queryClient.setQueryData(['relevant-mail'], relevantMail);
      queryClient.setQueryData(['conversations'], linkedThreads);
      queryClient.setQueryData(artifactQueryKey(51), comparisonDetail);
      queryClient.setQueryData(artifactVersionQueryKey(51, 3), comparisonContent);
    }),
  ],
} satisfies Meta<typeof Shown>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Tasks: Story = {};

export const TasksJustChanged: Story = {
  args: { changes },
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getAllByRole('button', { name: /^Undo/ })).toHaveLength(2);
  },
};

export const NoTasks: Story = { args: { tasks: [] } };

export const TasksNotLoaded: Story = { args: { tasks: [], tasksState: 'error' } };

export const Mail: Story = {
  args: { tab: 'mail' },
  play: async ({ canvasElement }) => {
    await userEvent.tab();
    await expect(within(canvasElement).getByRole('region', { name: 'Needs your answer' })).toBeInTheDocument();
  },
};

export const Artifact: Story = { args: { tab: 'artifact', artifactId: 51 } };

/** On a phone: one line above the composer. */
export const Folded: Story = { args: { isBeside: false, isOpen: false } };

export const FoldedJustChanged: Story = { args: { isBeside: false, isOpen: false, changes } };

export const Unfolded: Story = { args: { isBeside: false } };
