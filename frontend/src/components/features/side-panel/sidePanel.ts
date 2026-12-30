import { createContext, useContext } from 'react';

import type { Task } from '../../../types';
import type { TaskChange } from './panelTasks';

export type SidePanelTab = 'tasks' | 'mail' | 'artifact';

export interface SidePanelValue {
  tab: SidePanelTab;
  isOpen: boolean;
  /** Whether the panel has a place beside the chat; without, it unfolds above the composer. */
  isBeside: boolean;
  open: (tab: SidePanelTab) => void;
  /** The artifact of the third tab, which exists once one was opened. */
  artifactId: number | null;
  openArtifact: (id: number) => void;
  close: () => void;
  /** Open tasks, and those Janus finished since the last message. */
  tasks: Task[];
  tasksState: 'loading' | 'error' | 'ready';
  /** What Janus changed since the last message, by task id. */
  changes: ReadonlyMap<number, TaskChange>;
  /** Takes over what the user did to a task, so that it does not count as a change of Janus; `null`: it is gone. */
  adopt: (id: number, task: Task | null) => void;
}

/** Provided by the Chat page; elsewhere a chat has no panel. */
export const SidePanelContext = createContext<SidePanelValue | null>(null);

export const useSidePanel = (): SidePanelValue | null => useContext(SidePanelContext);

const STORAGE_KEY = 'janus.sidePanel';

export const readStoredPanel = (): SidePanelTab | null => {
  try {
    const stored = window.localStorage.getItem(STORAGE_KEY);
    return stored === 'tasks' || stored === 'mail' ? stored : null;
  } catch {
    return null;
  }
};

export const writeStoredPanel = (tab: SidePanelTab | null) => {
  try {
    if (tab) window.localStorage.setItem(STORAGE_KEY, tab);
    else window.localStorage.removeItem(STORAGE_KEY);
  } catch {
    // Ignore: the panel is then closed after a reload.
  }
};
