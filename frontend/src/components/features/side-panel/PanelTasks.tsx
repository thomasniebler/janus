import React, { useState } from 'react';
import { Hand, MessagesSquare, Plus, RefreshCw, Undo2 } from 'lucide-react';
import { useMutation, useQueryClient } from '@tanstack/react-query';

import { plannerApi } from '../../../api';
import { useChatNavigation } from '../../../contexts/chatNavigation';
import { haveSeveralOrigins } from '../../../lib/taskTree';
import type { ConversationSummary, Task } from '../../../types';
import { ThreadCloseQuestion } from '../ThreadCloseQuestion';
import { isDone as isThreadDone } from '../chatThreads';
import { conversationsQueryKey, useConversations } from '../janusConversations';
import { PLAN_QUERY_KEYS } from '../day/dayQueries';
import { groupTasks, tasksInQuestion, taskWhen, undoPatch, type TaskChange } from './panelTasks';
import { ReadOnlyTasksNotice } from '../planner/ReadOnlyTasksNotice';
import { ReminderList } from '../planner/ReminderList';
import { TaskDetails } from '../planner/TaskOrigin';
import { MUTED_CLASS } from './panelStyles';
import type { SidePanelValue } from './sidePanel';

const CHANGED_CLASS = 'bg-primary/10 uiv2:bg-v2-accent-soft uiv3:bg-v3-accent-soft uiv4:bg-[#ffe7b5]';

/** The thread that works on a task: the way there, and the question whether it should stop. */
const LinkedThread: React.FC<{ thread: ConversationSummary }> = ({ thread }) => {
  const { openConversation } = useChatNavigation();
  const needsApproval = thread.state === 'approval';
  const isWorking = thread.state === 'running' || thread.state === 'waiting';
  const Icon = needsApproval ? Hand : isWorking ? RefreshCw : MessagesSquare;
  return (
    <>
      <button
        type="button"
        onClick={() => openConversation(thread)}
        className={`flex min-h-7 items-center gap-1.5 hover:underline ${needsApproval ? 'text-[13px] text-amber-700 dark:text-amber-300' : MUTED_CLASS}`}
      >
        <Icon size={12} aria-hidden="true" />
        {needsApproval ? 'Thread needs your approval' : isWorking ? 'Thread is working' : 'Thread'}
      </button>
      <ThreadCloseQuestion thread={thread} className="py-1" />
    </>
  );
};

/** What Janus changed about a task, and the way back. */
const ChangeNote: React.FC<{ title: string; label: string; onUndo: () => void }> = ({ title, label, onUndo }) => (
  <p className="flex flex-wrap items-center gap-x-3 text-[13px]">
    <span className="min-w-0 break-words font-semibold text-primary dark:text-gray-100 uiv2:text-v2-accent uiv3:text-v3-ember uiv4:text-v4-ink">
      {label}
    </span>
    <button
      type="button"
      aria-label={`Undo: ${title}`}
      onClick={onUndo}
      className={`inline-flex min-h-8 items-center gap-1 hover:underline ${MUTED_CLASS}`}
    >
      <Undo2 size={13} aria-hidden="true" /> Undo
    </button>
  </p>
);

interface TaskRowProps {
  task: Task;
  /** The thread linked to it. */
  thread?: ConversationSummary;
  now: Date;
  isSubtask: boolean;
  showOrigin: boolean;
  change?: TaskChange;
  onDone: () => void;
  onUndo: () => void;
}

const TaskRow: React.FC<TaskRowProps> = ({ task, thread, now, isSubtask, showOrigin, change, onDone, onUndo }) => {
  const isAsked = thread?.close_asked === true;
  const isDone = isAsked || change?.label === 'Done';
  const hasClosedThread = isDone && thread != null && isThreadDone(thread);
  return (
    <li
      data-ui-item={`task:${task.id}`}
      className={`-mx-2 flex gap-3 rounded-lg px-2 py-1.5 uiv2:rounded-none uiv4:rounded-xl ${isSubtask ? 'pl-8' : ''} ${change || isAsked ? CHANGED_CLASS : ''}`}
    >
      {task.read_only ? (
        <span aria-hidden="true" className="mx-1.5 mt-2 h-2 w-2 shrink-0 rounded-full bg-gray-400" />
      ) : (
        <input
          type="checkbox"
          aria-label={`Mark ${task.title} done`}
          checked={isDone}
          disabled={isDone}
          onChange={onDone}
          className="mt-0.5 h-5 w-5 shrink-0 cursor-pointer accent-primary"
        />
      )}
      <div className="min-w-0 flex-1">
        <div className="flex items-baseline justify-between gap-2">
          <span className={`min-w-0 break-words text-[15px] ${isDone ? 'line-through' : ''}`}>{task.title}</span>
          <span className={`shrink-0 ${MUTED_CLASS}`}>{taskWhen(task, now)}</span>
        </div>
        <TaskDetails task={task} showOrigin={showOrigin} className={MUTED_CLASS} />
        {thread && !hasClosedThread && <LinkedThread thread={thread} />}
        {change && <ChangeNote title={task.title} label={hasClosedThread ? 'Done with its thread' : change.label} onUndo={onUndo} />}
      </div>
    </li>
  );
};

const AddTask: React.FC<{ onAdd: (title: string) => Promise<unknown>; isAdding: boolean }> = ({ onAdd, isAdding }) => {
  const [title, setTitle] = useState('');
  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!title.trim()) return;
    try {
      await onAdd(title.trim());
      setTitle('');
    } catch {
      // The panel says that it was not saved; the text stays for another try.
    }
  };
  return (
    <form
      onSubmit={submit}
      className="mt-3 flex items-center gap-2 rounded-lg bg-gray-500/10 px-3 uiv2:rounded-none uiv4:rounded-xl uiv4:bg-v4-surface-strong"
    >
      <Plus size={16} aria-hidden="true" className="shrink-0" />
      <input
        aria-label="Add a task"
        placeholder="Add a task"
        value={title}
        maxLength={300}
        onChange={(event) => setTitle(event.target.value)}
        className="min-h-11 min-w-0 flex-1 border-0! bg-transparent! px-0 text-base shadow-none! outline-none placeholder:text-gray-500 dark:placeholder:text-gray-400 md:text-[15px]"
      />
      {title.trim() && (
        <button type="submit" disabled={isAdding} className="min-h-9 shrink-0 px-1 text-sm font-semibold hover:underline">
          Add
        </button>
      )}
    </form>
  );
};

/** The user's tasks beside the chat: what Janus changed is marked and can be undone. */
export const PanelTasks: React.FC<{ panel: SidePanelValue }> = ({ panel }) => {
  const { tasks, tasksState, changes, adopt } = panel;
  const queryClient = useQueryClient();
  const { data: conversations = [] } = useConversations();
  const [ticked, setTicked] = useState<Task[]>([]);
  // A task takes its thread along, or asks about it.
  const refreshThreads = () => queryClient.invalidateQueries({ queryKey: conversationsQueryKey });
  const refresh = () =>
    Promise.all([refreshThreads(), ...PLAN_QUERY_KEYS.map((queryKey) => queryClient.invalidateQueries({ queryKey }))]);
  const finish = useMutation({
    mutationFn: (task: Task) => plannerApi.updateLocalTask(task.id, { status: 'Done' }),
    onSuccess: async (_response, task) => {
      setTicked((before) => [...before.filter((other) => other.id !== task.id), task]);
      await refreshThreads();
      adopt(task.id, null);
      return refresh();
    },
  });
  const undo = useMutation({
    mutationFn: async ({ task, before }: { task: Task; before?: Task }) =>
      before ? (await plannerApi.updateLocalTask(task.id, undoPatch(before))).data : (await plannerApi.deleteLocalItem('tasks', task.id), null),
    onSuccess: (restored, { task }) => {
      adopt(task.id, restored);
      return refresh();
    },
  });
  const add = useMutation({
    mutationFn: async (title: string) => (await plannerApi.createLocalTask({ title })).data,
    onSuccess: (task) => {
      adopt(task.id, task);
      return refresh();
    },
  });

  const now = new Date();
  const showOrigin = haveSeveralOrigins(tasks);
  const threadOf = (task: Task) => (task.read_only ? undefined : conversations.find((thread) => thread.todo?.id === task.id));
  const asked = tasksInQuestion(conversations, tasks, ticked);
  const groups = [...(asked.unknown.length > 0 ? [{ label: 'Ticked off', tasks: asked.unknown }] : []), ...groupTasks([...tasks, ...asked.known], now)];
  const hasFailed = finish.isError || undo.isError || add.isError;
  return (
    <>
      <ReadOnlyTasksNotice className="mb-3" />
      {tasksState === 'loading' && <p className={MUTED_CLASS}>Loading your tasks…</p>}
      {tasksState === 'error' && <p role="alert" className="text-sm text-red-600 dark:text-red-400">Your tasks could not be loaded.</p>}
      {tasksState === 'ready' && groups.length === 0 && <p className={MUTED_CLASS}>No open tasks.</p>}
      {hasFailed && <p role="alert" className="text-sm text-red-600 dark:text-red-400">That could not be saved. Please try again.</p>}
      {groups.map((group) => (
        <section key={group.label} aria-label={group.label} className="mb-3">
          <h3 className={`mb-1 font-semibold ${MUTED_CLASS}`}>{group.label}</h3>
          <ul className="space-y-1">
            {group.tasks.map((task) => (
              <TaskRow
                key={`${task.source}-${task.id}`}
                task={task}
                thread={threadOf(task)}
                now={now}
                showOrigin={showOrigin}
                isSubtask={!task.read_only && group.tasks.some((other) => !other.read_only && other.id === task.parent_task_id)}
                change={task.read_only ? undefined : changes.get(task.id)}
                onDone={() => finish.mutate(task)}
                onUndo={() => undo.mutate({ task, before: changes.get(task.id)?.before })}
              />
            ))}
          </ul>
        </section>
      ))}
      <AddTask onAdd={add.mutateAsync} isAdding={add.isPending} />
      <ReminderList
        frame={(list) => (
          <section aria-label="Reminders" className="mt-4">
            <h3 className={`mb-1 font-semibold ${MUTED_CLASS}`}>Reminders</h3>
            {list}
          </section>
        )}
      />
    </>
  );
};
