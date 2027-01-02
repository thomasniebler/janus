import { act, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { toolUndoApi, type ToolUndo } from '../../toolUndoApi';
import type { ToolCallRecord } from '../../types';
import { ToolCallInspector } from './ToolCallInspector';
import { ToolUndoButton } from './ToolUndoButton';

const call = (overrides: Partial<ToolCallRecord> = {}): ToolCallRecord => ({
  call_id: 'call-1',
  tool_id: 'tasks',
  tool_name: 'create_local_task',
  phase: 'end',
  args: { title: 'Call the bank' },
  args_truncated: false,
  result_preview: 'created',
  result_truncated: false,
  duration_ms: 12,
  ...overrides,
});

const offer = (callId: string, endsInMs = 600_000): ToolUndo => ({
  call_id: callId,
  tool_name: 'create_local_task',
  kind: 'task_created',
  expires_at: new Date(Date.now() + endsInMs).toISOString().replace('Z', ''), // the server sends UTC without a zone
  undone_at: null,
});

beforeEach(() => {
  vi.spyOn(toolUndoApi, 'open').mockResolvedValue([]);
  vi.spyOn(toolUndoApi, 'undo');
});
afterEach(() => {
  vi.useRealTimers();
  vi.restoreAllMocks();
});

describe('ToolUndoButton', () => {
  it('takes the call back and says so', async () => {
    vi.mocked(toolUndoApi.undo).mockResolvedValue(offer('call/1'));
    render(<ToolUndoButton callId="call/1" name="create_local_task" />);

    await userEvent.click(screen.getByRole('button', { name: 'Undo create_local_task' }));

    expect(toolUndoApi.undo).toHaveBeenCalledWith('call/1');
    expect(await screen.findByTestId('tool-undone')).toHaveTextContent('undone');
    expect(screen.queryByRole('button')).not.toBeInTheDocument();
  });

  it('says why undo did not work and can be pressed again', async () => {
    vi.mocked(toolUndoApi.undo).mockRejectedValue({ response: { status: 409, data: { detail: 'Undo did not work: the task list refused' } } });
    render(<ToolUndoButton callId="call-1" name="create_local_task" />);

    await userEvent.click(screen.getByRole('button', { name: 'Undo create_local_task' }));

    expect(await screen.findByRole('alert')).toHaveTextContent('the task list refused');
    expect(screen.getByRole('button', { name: 'Undo create_local_task' })).toBeEnabled();
  });

  it('says when the ten minutes are over', async () => {
    vi.mocked(toolUndoApi.undo).mockRejectedValue({ response: { status: 410, data: { detail: 'gone' } } });
    render(<ToolUndoButton callId="call-1" name="create_local_task" />);

    await userEvent.click(screen.getByRole('button', { name: 'Undo create_local_task' }));

    expect(await screen.findByRole('alert')).toHaveTextContent('This can no longer be undone.');
  });
});

describe('Undo on the tool line', () => {
  it('shows Undo on the call the server still offers, and keeps that call in sight among folded ones', async () => {
    vi.mocked(toolUndoApi.open).mockResolvedValue([offer('call-1'), offer('someone-elses-line')]);
    render(
      <ToolCallInspector
        calls={[call(), call({ call_id: 'call-2', tool_name: 'search_emails' }), call({ call_id: 'call-3', tool_name: 'add_memory_fact' })]}
      />,
    );

    expect(await screen.findByRole('button', { name: 'Undo create_local_task' })).toBeInTheDocument();
    expect(screen.getAllByRole('button', { name: /^Undo / })).toHaveLength(1);
    expect(screen.getByRole('button', { name: /2 tools used/ })).toBeInTheDocument();
  });

  it('asks nothing for tools that cannot be undone, or for a call that is still running', () => {
    render(<ToolCallInspector calls={[call({ tool_name: 'search_emails' }), call({ call_id: 'call-2', phase: 'start' })]} />);
    expect(toolUndoApi.open).not.toHaveBeenCalled();
  });

  it('asks again when another undoable call finishes', async () => {
    const { rerender } = render(<ToolCallInspector calls={[call()]} />);
    await waitFor(() => expect(toolUndoApi.open).toHaveBeenCalledWith(false));

    vi.mocked(toolUndoApi.open).mockResolvedValue([offer('call-2')]);
    rerender(<ToolCallInspector calls={[call(), call({ call_id: 'call-2', tool_name: 'add_memory_fact' })]} />);

    expect(await screen.findByRole('button', { name: 'Undo add_memory_fact' })).toBeInTheDocument();
    expect(toolUndoApi.open).toHaveBeenLastCalledWith(true);
  });

  it('asks afresh for the first call that finishes in a message shown without one', async () => {
    // Another message may have asked seconds ago; that shared answer is older than this call.
    const { rerender } = render(<ToolCallInspector calls={[call({ phase: 'start' })]} />);
    expect(toolUndoApi.open).not.toHaveBeenCalled();

    vi.mocked(toolUndoApi.open).mockResolvedValue([offer('call-1')]);
    rerender(<ToolCallInspector calls={[call()]} />);

    expect(await screen.findByRole('button', { name: 'Undo create_local_task' })).toBeInTheDocument();
    expect(toolUndoApi.open).toHaveBeenCalledTimes(1);
    expect(toolUndoApi.open).toHaveBeenCalledWith(true);
  });

  it('takes the button away when the time is up', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    vi.mocked(toolUndoApi.open).mockResolvedValue([offer('call-1', 2000)]);
    render(<ToolCallInspector calls={[call()]} />);
    expect(await screen.findByRole('button', { name: 'Undo create_local_task' })).toBeInTheDocument();

    await act(() => vi.advanceTimersByTimeAsync(2500));

    expect(screen.queryByRole('button', { name: 'Undo create_local_task' })).not.toBeInTheDocument();
  });

  it('shows the call without Undo when the server cannot be asked', async () => {
    vi.mocked(toolUndoApi.open).mockRejectedValue(new Error('offline'));
    render(<ToolCallInspector calls={[call()]} />);
    await waitFor(() => expect(toolUndoApi.open).toHaveBeenCalled());
    expect(screen.queryByRole('button', { name: /^Undo / })).not.toBeInTheDocument();
  });
});
