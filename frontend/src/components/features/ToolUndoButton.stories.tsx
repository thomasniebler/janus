import type { Meta, StoryObj } from '@storybook/react';
import { neverResolving, withApiOverride } from '../../test/storybookQueryClient';
import { toolUndoApi } from '../../toolUndoApi';
import { ToolUndoButton } from './ToolUndoButton';

const meta = {
  title: 'Features/Chat/ToolUndoButton',
  component: ToolUndoButton,
  args: { callId: 'call-1', name: 'create_local_task' },
} satisfies Meta<typeof ToolUndoButton>;

export default meta;
type Story = StoryObj<typeof meta>;

/** A call that can still be undone: click to see it wait for the server. */
export const Offered: Story = { decorators: [withApiOverride(toolUndoApi, 'undo', () => neverResolving())] };

/** Click to see the call taken back. */
export const Undone: Story = {
  decorators: [
    withApiOverride(toolUndoApi, 'undo', () =>
      Promise.resolve({ call_id: 'call-1', tool_name: 'create_local_task', kind: 'task_created', expires_at: '2027-01-01T07:10:00', undone_at: '2027-01-01T07:02:00' }),
    ),
  ],
};

/** The inverse failed, for example because the calendar refused: click to see the reason. */
export const Failed: Story = {
  decorators: [
    withApiOverride(toolUndoApi, 'undo', () =>
      Promise.reject({ response: { status: 409, data: { detail: 'Undo did not work: the calendar refused the change' } } }),
    ),
  ],
};

/** The ten minutes are over: click to see it said. */
export const TooLate: Story = {
  decorators: [withApiOverride(toolUndoApi, 'undo', () => Promise.reject({ response: { status: 410, data: { detail: 'gone' } } }))],
};
