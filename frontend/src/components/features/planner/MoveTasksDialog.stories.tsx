import type { Meta, StoryObj } from '@storybook/react';

import { MoveTasksDialog } from './MoveTasksDialog';
import { taskBackends } from './taskBackendFixtures';

const [janus, google] = taskBackends().options;

const meta = {
  title: 'Features/Planner/MoveTasksDialog',
  component: MoveTasksDialog,
  args: { target: google, origins: [janus], isChosen: false, isPending: false, onChoose: () => undefined, onCancel: () => undefined },
} satisfies Meta<typeof MoveTasksDialog>;

export default meta;
type Story = StoryObj<typeof meta>;

export const ToAService: Story = {};
/** Tasks that come from a service can be deleted there after the move. */
export const FromAService: Story = { args: { target: janus, origins: [google] } };
export const LeftBehind: Story = { args: { isChosen: true } };
export const Moving: Story = { args: { isPending: true } };
