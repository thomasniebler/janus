import { useCallback, useEffect, useMemo, useState } from 'react';

import { useChatSession, type ChatMessage } from '../../../contexts/chatSession';
import type { Task } from '../../../types';
import { useDayTasks } from '../day/dayQueries';
import { compareTasks } from './panelTasks';
import { readStoredPanel, writeStoredPanel, type SidePanelTab, type SidePanelValue } from './sidePanel';

/** Tools of Janus that read or change the tasks of the panel. */
const TASK_TOOLS = new Set([
  'list_tasks',
  'get_task_detail',
  'list_local_tasks',
  'get_local_task',
  'create_local_task',
  'update_local_task',
  'complete_local_task',
  'move_local_task',
  'reorder_local_task',
]);

const NO_TASKS: Task[] = [];

/** Whether the newest reply of Janus has to do with tasks. */
const isAboutTasks = (messages: ChatMessage[]): boolean => {
  const last = messages[messages.length - 1];
  return last?.role === 'assistant' && (last.toolCalls ?? []).some((call) => TASK_TOOLS.has(call.tool_name));
};

/**
 * Whether the reply on the screen was written while the page was open. A short one can be complete before
 * the page ever drew it unfinished, so this does not ask whether Janus is still writing. A chat has no id
 * (`null`) until it is stored, which can be after the reply; it stays the same chat.
 */
const useIsLive = (conversationId: number | null, isBusy: boolean): boolean => {
  const [liveId, setLiveId] = useState<number | null | undefined>(undefined);
  if ((isBusy || liveId === null) && liveId !== conversationId) setLiveId(conversationId);
  return isBusy || liveId === conversationId;
};

/**
 * The open tasks, and what changed about them since the user's last message. When Janus starts on a
 * message, the list as it stands is what later ones are compared with.
 */
const useTaskChanges = (isBusy: boolean) => {
  const { data, isError } = useDayTasks();
  const [before, setBefore] = useState<Task[] | null>(null);
  const [wasBusy, setWasBusy] = useState(false);
  if (isBusy !== wasBusy) {
    setWasBusy(isBusy);
    if (isBusy) setBefore(data ?? null);
  }
  const compared = useMemo(() => {
    const { changes, finished } = compareTasks(before ?? data ?? NO_TASKS, data ?? before ?? NO_TASKS, new Date());
    return { changes, tasks: [...(data ?? NO_TASKS), ...finished] };
  }, [before, data]);
  const adopt = useCallback(
    (id: number, task: Task | null) =>
      setBefore((previous) => {
        if (!previous) return previous;
        const others = previous.filter((other) => other.read_only || other.id !== id);
        return task ? [...others, task] : others;
      }),
    []
  );
  const tasksState: SidePanelValue['tasksState'] = data ? 'ready' : isError ? 'error' : 'loading';
  return { ...compared, adopt, tasksState };
};

/**
 * The panel of the Chat page. It opens beside the chat when Janus turns to the user's tasks; where it
 * has no place there it stays folded, and its line says that something changed.
 */
export const useSidePanelState = (isBeside: boolean): SidePanelValue => {
  const { messages, isBusy, activeConversationId } = useChatSession();
  const { tasks, changes, adopt, tasksState } = useTaskChanges(isBusy);
  const [tab, setTab] = useState<SidePanelTab>(() => readStoredPanel() ?? 'tasks');
  const [isOpenBeside, setIsOpenBeside] = useState(() => readStoredPanel() !== null);
  const [isUnfolded, setIsUnfolded] = useState(false);

  const isLive = useIsLive(activeConversationId, isBusy);
  const aboutTasks = isLive && isAboutTasks(messages);
  const [wasAboutTasks, setWasAboutTasks] = useState(false);
  if (aboutTasks !== wasAboutTasks) {
    setWasAboutTasks(aboutTasks);
    if (aboutTasks) {
      setTab('tasks');
      setIsOpenBeside(true);
    }
  }
  useEffect(() => writeStoredPanel(isOpenBeside ? tab : null), [isOpenBeside, tab]);

  const setIsOpen = isBeside ? setIsOpenBeside : setIsUnfolded;
  const open = useCallback(
    (next: SidePanelTab) => {
      setTab(next);
      setIsOpen(true);
    },
    [setIsOpen]
  );
  const [artifactId, setArtifactId] = useState<number | null>(null);
  const openArtifact = useCallback(
    (id: number) => {
      setArtifactId(id);
      open('artifact');
    },
    [open]
  );
  const close = useCallback(() => setIsOpen(false), [setIsOpen]);
  const isOpen = isBeside ? isOpenBeside : isUnfolded;
  return useMemo(
    () => ({ tab, isOpen, isBeside, open, artifactId, openArtifact, close, tasks, tasksState, changes, adopt }),
    [tab, isOpen, isBeside, open, artifactId, openArtifact, close, tasks, tasksState, changes, adopt]
  );
};
