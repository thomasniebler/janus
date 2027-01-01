import React from 'react';
import { useQuery } from '@tanstack/react-query';
import { useSearchParams } from 'react-router-dom';
import { BookOpen, Brain, Database, FileText, History, Network, Scale, Shapes, Sparkles, Tags } from 'lucide-react';
import { authApi } from '../api';
import { PageSectionNav } from '../components/layout/PageSectionNav';
import { KnowledgeGraphManager } from '../components/features/KnowledgeGraphManager';
import { KnowledgeSourcesManager } from '../components/features/KnowledgeSourcesManager';
import { WikiManager } from '../components/features/WikiManager';
import { ArtifactsTab } from '../components/features/artifacts/ArtifactsTab';
import { AboutYou } from '../components/features/memory/AboutYou';
import { MemoryManager } from '../components/features/MemoryManager';
import { TopicManager } from '../components/features/TopicManager';
import { SkillManager } from '../components/features/SkillManager';
import { YearInReview } from '../components/features/YearInReview';
import { RuleManager } from '../components/features/RuleManager';
import { badgeOf, suggestionCount, useSuggestionCounts } from '../components/features/suggestionCounts';
import { ErrorBoundary } from '../components/ui/ErrorBoundary';
import { HelpTip } from '../components/ui/HelpTip';
import { useTabbedPageContext } from '../hooks/pageContextSections';

type TabId = 'about' | 'facts' | 'topics' | 'artifacts' | 'documents' | 'knowledge' | 'wiki' | 'review' | 'rules' | 'skills';

const MEMORY_SECTION_IDS: Record<TabId, { tabId: string; panelId: string }> = {
  about: { tabId: 'memory-tab-about', panelId: 'memory-panel-about' },
  facts: { tabId: 'memory-tab-facts', panelId: 'memory-panel-facts' },
  topics: { tabId: 'memory-tab-topics', panelId: 'memory-panel-topics' },
  skills: { tabId: 'memory-tab-skills', panelId: 'memory-panel-skills' },
  artifacts: { tabId: 'memory-tab-artifacts', panelId: 'memory-panel-artifacts' },
  documents: { tabId: 'memory-tab-documents', panelId: 'memory-panel-documents' },
  knowledge: { tabId: 'memory-tab-knowledge', panelId: 'memory-panel-knowledge' },
  wiki: { tabId: 'memory-tab-wiki', panelId: 'memory-panel-wiki' },
  review: { tabId: 'memory-tab-review', panelId: 'memory-panel-review' },
  rules: { tabId: 'memory-tab-rules', panelId: 'memory-panel-rules' },
};

const TABS = [
  { id: 'about' as const, name: 'About you', icon: Brain, isMain: true, ...MEMORY_SECTION_IDS.about },
  { id: 'topics' as const, name: 'Topics', icon: Tags, isMain: true, ...MEMORY_SECTION_IDS.topics },
  { id: 'skills' as const, name: 'Skills', icon: Sparkles, isMain: true, ...MEMORY_SECTION_IDS.skills },
  { id: 'artifacts' as const, name: 'Artifacts', icon: Shapes, isMain: true, ...MEMORY_SECTION_IDS.artifacts },
  { id: 'documents' as const, name: 'Documents', icon: FileText, isMain: true, ...MEMORY_SECTION_IDS.documents },
  { id: 'wiki' as const, name: 'Wiki', icon: BookOpen, isMain: true, ...MEMORY_SECTION_IDS.wiki },
  { id: 'review' as const, name: 'Year in Review', icon: History, isMain: true, ...MEMORY_SECTION_IDS.review },
  { id: 'facts' as const, name: 'All facts', icon: Database, isMain: false, ...MEMORY_SECTION_IDS.facts },
  { id: 'knowledge' as const, name: 'Search and connections', icon: Network, isMain: false, ...MEMORY_SECTION_IDS.knowledge },
  { id: 'rules' as const, name: 'Mail Prioritization Rules', icon: Scale, isMain: false, ...MEMORY_SECTION_IDS.rules },
];

const isTabId = (value: string | null): value is TabId => value !== null && Object.hasOwn(MEMORY_SECTION_IDS, value);

/** The skill library, with its controls for who may change it. */
const SkillsTab: React.FC = () => {
  const { data: currentUser } = useQuery({ queryKey: ['me'], queryFn: async () => (await authApi.getMe()).data });
  return <SkillManager isAdmin={currentUser?.is_admin ?? false} />;
};

/** One tab's panel; its content is mounted only while the tab is active. */
const TabPanel: React.FC<{ id: TabId; activeTab: TabId; children: React.ReactNode }> = ({ id, activeTab, children }) => {
  const active = id === activeTab;
  return (
    <section
      id={MEMORY_SECTION_IDS[id].panelId}
      role="tabpanel"
      aria-labelledby={MEMORY_SECTION_IDS[id].tabId}
      hidden={!active}
      tabIndex={active ? 0 : -1}
    >
      {active && <div className="animate-in slide-in-from-right-4 duration-300">{children}</div>}
    </section>
  );
};

const MemoryPage: React.FC = () => {
  const [searchParams, setSearchParams] = useSearchParams();
  const requestedTab = searchParams.get('tab');
  const activeTab = isTabId(requestedTab) ? requestedTab : 'about';

  const suggestions = useSuggestionCounts();
  // The main tabs always show; the other pages are linked from "About you" and join the row while open
  // or while something on them waits for the user.
  const tabs = TABS.map((tab) =>
    tab.id === 'wiki' || tab.id === 'knowledge' || tab.id === 'skills' ? { ...tab, ...badgeOf(suggestionCount(suggestions, tab.id)) } : { ...tab, badge: 0 }
  ).filter((tab) => tab.isMain || tab.id === activeTab || tab.badge);

  // Which tab Janus sees in chat (JAN-250); the tab's list comes from its own section.
  useTabbedPageContext('Memory', 'Memory', tabs, activeTab);

  const handleTabChange = (tabId: TabId) => {
    const nextSearchParams = new URLSearchParams(searchParams);

    if (tabId !== 'about') nextSearchParams.set('tab', tabId);
    else nextSearchParams.delete('tab');

    setSearchParams(nextSearchParams);
  };

  return (
    <div className="space-y-4 md:space-y-6 animate-in fade-in duration-500">
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-1">
            <h1 className="text-2xl md:text-3xl font-bold tracking-tight">Memory</h1>
            <HelpTip label="Memory">What Janus knows about you, where it comes from, and how to correct it.</HelpTip>
          </div>
        </div>
      </div>

      <div className="space-y-4 md:space-y-6">
        <PageSectionNav
          sections={[{ items: tabs }]}
          activeId={activeTab}
          onSelect={(tabId) => handleTabChange(tabId as TabId)}
          ariaLabel="Memory sections"
        />

        <div className="min-w-0">
          <TabPanel id="about" activeTab={activeTab}>
            <ErrorBoundary title="About you crashed">
              <AboutYou />
            </ErrorBoundary>
          </TabPanel>

          <TabPanel id="facts" activeTab={activeTab}>
            <ErrorBoundary title="Facts crashed">
              <MemoryManager />
            </ErrorBoundary>
          </TabPanel>

          <TabPanel id="topics" activeTab={activeTab}>
            <ErrorBoundary title="Topic manager crashed">
              <TopicManager />
            </ErrorBoundary>
          </TabPanel>

          <TabPanel id="skills" activeTab={activeTab}>
            <ErrorBoundary title="Skills crashed">
              <SkillsTab />
            </ErrorBoundary>
          </TabPanel>

          <TabPanel id="artifacts" activeTab={activeTab}>
            <ErrorBoundary title="Artifacts crashed">
              <ArtifactsTab />
            </ErrorBoundary>
          </TabPanel>

          <TabPanel id="documents" activeTab={activeTab}>
            <ErrorBoundary title="Documents crashed">
              <KnowledgeSourcesManager />
            </ErrorBoundary>
          </TabPanel>

          <TabPanel id="knowledge" activeTab={activeTab}>
            <ErrorBoundary title="Knowledge crashed">
              <KnowledgeGraphManager />
            </ErrorBoundary>
          </TabPanel>

          <TabPanel id="wiki" activeTab={activeTab}>
            <ErrorBoundary title="Wiki crashed">
              <WikiManager />
            </ErrorBoundary>
          </TabPanel>

          <TabPanel id="review" activeTab={activeTab}>
            <ErrorBoundary title="Year in Review crashed">
              <YearInReview />
            </ErrorBoundary>
          </TabPanel>

          <TabPanel id="rules" activeTab={activeTab}>
            <div className="space-y-4 md:space-y-6">
              <ErrorBoundary title="Rule management crashed">
                <RuleManager />
              </ErrorBoundary>
            </div>
          </TabPanel>
        </div>
      </div>
    </div>
  );
};

export default MemoryPage;
