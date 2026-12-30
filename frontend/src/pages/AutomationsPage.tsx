import React from 'react';
import { ListChecks, Newspaper, Zap } from 'lucide-react';
import { Link, useSearchParams } from 'react-router-dom';

import { BriefingTab } from '../components/features/BriefingTab';
import { RuntimeTriggerManager } from '../components/features/RuntimeTriggerManager';
import { RunsTab } from '../components/features/tasks/RunsTab';
import { useOpenProposalCount } from '../components/features/triggers/triggerProposalCount';
import { PageSectionNav } from '../components/layout/PageSectionNav';
import { proposalBadgeLabel } from '../components/layout/useNavItems';
import { ErrorBoundary } from '../components/ui/ErrorBoundary';
import { HelpTip } from '../components/ui/HelpTip';
import { useTabbedPageContext } from '../hooks/pageContextSections';

const TABS = [
  { id: 'automations', name: 'Automations', icon: Zap, tabId: 'automations-tab-automations', panelId: 'automations-panel-automations' },
  { id: 'runs', name: 'Runs', icon: ListChecks, tabId: 'automations-tab-runs', panelId: 'automations-panel-runs' },
  { id: 'briefing', name: 'Daily briefing', icon: Newspaper, tabId: 'automations-tab-briefing', panelId: 'automations-panel-briefing' },
] as const;
type TabId = (typeof TABS)[number]['id'];

const CONTENT: Record<TabId, { crashed: string; Component: React.FC }> = {
  automations: { crashed: 'The automations crashed', Component: RuntimeTriggerManager },
  runs: { crashed: 'The runs crashed', Component: RunsTab },
  briefing: { crashed: 'The daily briefing settings crashed', Component: BriefingTab },
};

/**
 * Everything Janus does without being asked in chat: the automations themselves, their runs with steps and
 * tool trace (JAN-204), and the settings of the briefing, the Secretary and vacation mode.
 * The tab and an open run live in the URL (`?tab=runs&kind=trigger&task=<id>`) so they can be linked.
 */
const AutomationsPage: React.FC = () => {
  const [searchParams, setSearchParams] = useSearchParams();
  const active = TABS.find((tab) => tab.id === searchParams.get('tab')) ?? TABS[0];
  const openProposals = useOpenProposalCount();
  const selectTab = (tab: string) => setSearchParams({ tab });
  useTabbedPageContext('Automations', 'Automations', TABS, active.id, selectTab);
  const { crashed, Component } = CONTENT[active.id];
  const items = TABS.map((tab) =>
    tab.id === 'automations' ? { ...tab, badge: openProposals, badgeLabel: proposalBadgeLabel(openProposals) } : tab
  );

  return (
    <div className="space-y-4 md:space-y-6 animate-in fade-in duration-500">
      <div className="flex items-center gap-1">
        <h1 className="text-2xl md:text-3xl font-bold tracking-tight">Automations</h1>
        <HelpTip label="Automations">
          What Janus does by itself, at a time or when something happens. Each time it does so is a run.{' '}
          <Link to="/docs/runtime-triggers">Read the documentation</Link>
        </HelpTip>
      </div>
      <PageSectionNav sections={[{ items }]} activeId={active.id} onSelect={selectTab} ariaLabel="Automations sections" />
      <section key={active.id} id={active.panelId} role="tabpanel" aria-labelledby={active.tabId} tabIndex={0} className="min-w-0">
        <ErrorBoundary title={crashed}>
          <Component />
        </ErrorBoundary>
      </section>
    </div>
  );
};

export default AutomationsPage;
