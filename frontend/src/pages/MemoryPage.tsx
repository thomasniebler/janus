import React from 'react';
import { useSearchParams } from 'react-router-dom';
import { BookOpen, Brain, FileText, History, Network, Scale, Tags } from 'lucide-react';
import { PageSectionNav } from '../components/layout/PageSectionNav';
import { KnowledgeGraphManager } from '../components/features/KnowledgeGraphManager';
import { KnowledgeSourcesManager } from '../components/features/KnowledgeSourcesManager';
import { WikiManager } from '../components/features/WikiManager';
import { MemoryManager } from '../components/features/MemoryManager';
import { TopicManager } from '../components/features/TopicManager';
import { YearInReview } from '../components/features/YearInReview';
import { RuleManager } from '../components/features/RuleManager';
import { Card } from '../components/ui/Card';
import { ErrorBoundary } from '../components/ui/ErrorBoundary';
import { useTabbedPageContext } from '../hooks/pageContextSections';

type TabId = 'facts' | 'topics' | 'documents' | 'knowledge' | 'wiki' | 'review' | 'rules';

const MEMORY_SECTION_IDS: Record<TabId, { tabId: string; panelId: string }> = {
  facts: { tabId: 'memory-tab-facts', panelId: 'memory-panel-facts' },
  topics: { tabId: 'memory-tab-topics', panelId: 'memory-panel-topics' },
  documents: { tabId: 'memory-tab-documents', panelId: 'memory-panel-documents' },
  knowledge: { tabId: 'memory-tab-knowledge', panelId: 'memory-panel-knowledge' },
  wiki: { tabId: 'memory-tab-wiki', panelId: 'memory-panel-wiki' },
  review: { tabId: 'memory-tab-review', panelId: 'memory-panel-review' },
  rules: { tabId: 'memory-tab-rules', panelId: 'memory-panel-rules' },
};

const isTabId = (value: string | null): value is TabId => value !== null && Object.hasOwn(MEMORY_SECTION_IDS, value);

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
  const activeTab = isTabId(requestedTab) ? requestedTab : 'facts';

  const tabs = [
    { id: 'facts' as const, name: 'Agent Memory', icon: Brain, ...MEMORY_SECTION_IDS.facts },
    { id: 'topics' as const, name: 'Topics', icon: Tags, ...MEMORY_SECTION_IDS.topics },
    { id: 'documents' as const, name: 'Documents', icon: FileText, ...MEMORY_SECTION_IDS.documents },
    { id: 'knowledge' as const, name: 'Knowledge', icon: Network, ...MEMORY_SECTION_IDS.knowledge },
    { id: 'wiki' as const, name: 'Wiki', icon: BookOpen, ...MEMORY_SECTION_IDS.wiki },
    { id: 'review' as const, name: 'Year in Review', icon: History, ...MEMORY_SECTION_IDS.review },
    { id: 'rules' as const, name: 'Mail Prioritization Rules', icon: Scale, ...MEMORY_SECTION_IDS.rules },
  ];

  // Which tab Janus sees in chat (JAN-250); the tab's list comes from its own section.
  useTabbedPageContext('Memory', 'Memory & Knowledge', tabs, activeTab);

  const handleTabChange = (tabId: TabId) => {
    const nextSearchParams = new URLSearchParams(searchParams);

    if (tabId !== 'facts') nextSearchParams.set('tab', tabId);
    else nextSearchParams.delete('tab');

    setSearchParams(nextSearchParams);
  };

  return (
    <div className="space-y-6 animate-in fade-in duration-500">
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <h1 className="text-3xl font-bold tracking-tight">Memory & Knowledge</h1>
          <p className="text-gray-500 dark:text-gray-400 mt-1">
            Manage durable agent memory and the rules that shape how Janus classifies incoming mail.
          </p>
        </div>
      </div>

      <div className="space-y-6">
        <PageSectionNav
          sections={[{ items: tabs }]}
          activeId={activeTab}
          onSelect={(tabId) => handleTabChange(tabId as TabId)}
          ariaLabel="Memory and knowledge sections"
        />

        <div className="min-w-0">
          <TabPanel id="facts" activeTab={activeTab}>
            <ErrorBoundary title="Agent memory crashed">
              <MemoryManager />
            </ErrorBoundary>
          </TabPanel>

          <TabPanel id="topics" activeTab={activeTab}>
            <ErrorBoundary title="Topic manager crashed">
              <TopicManager />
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
            <div className="space-y-6">
              <Card className="p-5">
                <p className="text-sm text-gray-600 dark:text-gray-300">
                  These rules are part of Janus knowledge and shape how incoming mail is prioritized. You can ask Janus
                  using the chat sidebar to help draft or refine a rule, then manage it here.
                </p>
              </Card>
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
