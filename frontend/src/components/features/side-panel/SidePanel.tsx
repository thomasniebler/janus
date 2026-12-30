import React from 'react';
import { ChevronDown, ChevronUp, ListChecks, X } from 'lucide-react';

import { Button } from '../../ui/Button';
import { ArtifactView } from '../artifacts/ArtifactView';
import { PanelMail } from './PanelMail';
import { PanelTasks } from './PanelTasks';
import { useRelevantMail } from './relevantMail';
import { useSidePanel, type SidePanelTab, type SidePanelValue } from './sidePanel';

const plural = (count: number, one: string, many: string) => `${count} ${count === 1 ? one : many}`;

const TAB_NAMES: Record<SidePanelTab, string> = { tasks: 'Tasks', mail: 'Mail', artifact: 'Artifact' };

const useCounts = (panel: SidePanelValue) => {
  const { data } = useRelevantMail();
  return {
    tasks: panel.tasks.length - [...panel.changes.values()].filter((change) => change.label === 'Done').length,
    changed: panel.changes.size,
    mails: data?.needs_answer.length ?? 0,
  };
};

const PanelContent: React.FC<{ panel: SidePanelValue }> = ({ panel }) => {
  const counts = useCounts(panel);
  const { tab, open, close, isBeside } = panel;
  const closeUnfolded = () => !isBeside && close();
  const tabButton = (id: SidePanelTab, label: string, count: number) => (
    <button
      type="button"
      role="tab"
      aria-selected={tab === id}
      onClick={() => open(id)}
      className={`min-h-10 rounded-full px-4 text-sm font-semibold uiv2:rounded-none uiv3:rounded-md ${
        tab === id
          ? 'bg-primary/10 text-primary dark:text-gray-100 uiv2:bg-v2-accent-soft uiv2:text-v2-accent uiv3:bg-v3-accent-soft uiv3:text-v3-text uiv4:bg-v4-surface-strong uiv4:text-v4-ink'
          : 'text-gray-500 hover:bg-gray-500/10 dark:text-gray-400 uiv2:text-v2-text-muted uiv3:text-v3-text-muted uiv4:text-v4-ink-muted'
      }`}
    >
      {label}
      {count > 0 && ` ${count}`}
    </button>
  );
  return (
    <>
      <div className="flex items-center justify-between gap-2 border-b border-gray-200 p-3 dark:border-gray-700 uiv2:border-v2-border uiv3:border-v3-border uiv4:border-v4-bg">
        <div role="tablist" aria-label="Beside the chat" className="flex gap-1">
          {tabButton('tasks', 'Tasks', counts.tasks)}
          {tabButton('mail', 'Mail', counts.mails)}
          {panel.artifactId != null && tabButton('artifact', 'Artifact', 0)}
        </div>
        <button
          type="button"
          aria-label="Close tasks and mail"
          onClick={close}
          className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full hover:bg-gray-500/10"
        >
          {isBeside ? <X size={18} aria-hidden="true" /> : <ChevronDown size={18} aria-hidden="true" />}
        </button>
      </div>
      <div role="tabpanel" aria-label={TAB_NAMES[tab]} className="min-h-0 flex-1 overflow-y-auto px-4 py-3">
        {tab === 'tasks' && <PanelTasks panel={panel} />}
        {tab === 'mail' && <PanelMail onAsked={closeUnfolded} />}
        {tab === 'artifact' && panel.artifactId != null && (
          <ArtifactView key={panel.artifactId} id={panel.artifactId} onAsked={closeUnfolded} onDeleted={() => open('tasks')} />
        )}
      </div>
    </>
  );
};

const FRAME_CLASS =
  'flex min-h-0 flex-col overflow-hidden rounded-2xl border border-gray-200 bg-white dark:border-gray-700 dark:bg-gray-900 uiv2:rounded-none uiv2:border-v2-border-bright uiv2:bg-v2-bg uiv3:rounded-md uiv3:border-v3-border uiv3:bg-v3-bg uiv4:rounded-[28px] uiv4:border-v4-bg uiv4:bg-[#fffaf0] uiv4:text-v4-ink';

/** Tasks and relevant mail, in the column (or UIv2's sidebar) beside the chat. */
export const SidePanel: React.FC<{ className?: string }> = ({ className = '' }) => {
  const panel = useSidePanel();
  return panel ? (
    <section aria-label="Tasks and mail" className={`${FRAME_CLASS} ${className}`}>
      <PanelContent panel={panel} />
    </section>
  ) : null;
};

/** Opens the panel beside the chat; nothing where it is open or has no place there. */
export const ShowPanelButton: React.FC = () => {
  const panel = useSidePanel();
  if (!panel?.isBeside || panel.isOpen) return null;
  return (
    <Button type="button" variant="ghost" size="sm" className="whitespace-nowrap" onClick={() => panel.open(panel.tab)} icon={<ListChecks size={14} />}>
      Tasks and mail
    </Button>
  );
};

/** The unfolded panel, over the transcript it stands in. */
export const SidePanelOverlay: React.FC = () => {
  const panel = useSidePanel();
  if (!panel?.isOpen || panel.isBeside) return null;
  return (
    <section aria-label="Tasks and mail" className={`absolute inset-x-2 inset-y-2 z-20 shadow-2xl ${FRAME_CLASS}`}>
      <PanelContent panel={panel} />
    </section>
  );
};

/** Where the panel has no place beside the chat: one line above the composer that unfolds it over the transcript. */
export const SidePanelFold: React.FC = () => {
  const panel = useSidePanel();
  if (!panel || panel.isBeside || panel.isOpen) return null;
  return <Fold panel={panel} />;
};

const Fold: React.FC<{ panel: SidePanelValue }> = ({ panel }) => {
  const counts = useCounts(panel);
  const parts = [
    counts.tasks > 0 && plural(counts.tasks, 'task', 'tasks'),
    counts.changed > 0 && `${counts.changed} just changed`,
    counts.changed === 0 && counts.mails > 0 && `${plural(counts.mails, 'mail', 'mails')} to answer`,
  ].filter(Boolean);
  const hasNews = counts.changed > 0;
  return (
    <button
      type="button"
      aria-expanded={false}
      onClick={() => panel.open(hasNews ? 'tasks' : counts.tasks === 0 && counts.mails > 0 ? 'mail' : panel.tab)}
      className={`mx-3 mb-2 flex min-h-11 shrink-0 items-center gap-2.5 rounded-xl px-4 text-left text-sm font-semibold uiv2:rounded-none uiv4:rounded-full ${
        hasNews
          ? 'bg-primary/15 uiv2:bg-v2-accent-soft uiv2:text-v2-accent uiv3:bg-v3-accent-soft uiv4:bg-[#ffe7b5] uiv4:text-v4-ink'
          : 'bg-gray-500/10 uiv4:bg-v4-surface-strong uiv4:text-v4-ink'
      }`}
    >
      <ListChecks size={16} aria-hidden="true" className="shrink-0" />
      <span className="min-w-0 flex-1 truncate">{parts.join(', ') || 'Tasks and mail'}</span>
      <ChevronUp size={16} aria-hidden="true" className="shrink-0" />
    </button>
  );
};
