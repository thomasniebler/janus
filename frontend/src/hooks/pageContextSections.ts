import { useNavigate } from 'react-router-dom';

import type { PageActions } from '../contexts/uiActions';
import { pageItem } from '../lib/pageContext';
import type {
  AgentMemoryFact,
  CalendarEvent,
  Email,
  Task,
  TopicStatus,
  TriggerDefinition,
} from '../types';
import { usePageContext, usePageContextSection } from './usePageContext';

/**
 * Per-page snapshots for the chat's page context (JAN-250). Each hook takes
 * the data a page or section already holds and publishes only what is
 * visible, as ids and short labels: subjects and senders, titles, summaries.
 * Never mail bodies, snippets, message text, or detail fields.
 *
 * The same hooks register the page actions each page supports (JAN-251): the
 * ids Janus may act on are the ones published here.
 */

/** An email's label: subject and sender only. */
export const emailPageItem = (email: Email) =>
  pageItem('email', email.id, `${email.subject || '(no subject)'} — from ${email.sender}`);

/**
 * A tabbed page (Memory, Settings): the active tab's name and id. With
 * `selectTab`, a page action that navigates to `/<page>?tab=...` while the page
 * is already open switches the tab (Settings keeps its tab in state, JAN-251).
 */
export const useTabbedPageContext = (
  page: string,
  title: string,
  tabs: ReadonlyArray<{ id: string; name: string }>,
  activeTab: string,
  selectTab?: (tab: string) => void
) => {
  const tabName = tabs.find((tab) => tab.id === activeTab)?.name ?? activeTab;
  const id = page.toLowerCase();
  const actions: PageActions | null = selectTab
    ? { page: id, path: `/${id}`, filters: { tab: { values: tabs.map((tab) => tab.id), get: () => activeTab, set: selectTab } } }
    : null;
  usePageContext({ page: `${page} › ${tabName}`, title, filters: { tab: activeTab } }, actions);
};

/** Planner-owned and imported events allocate ids independently, so the source qualifies the id. */
export const calendarEventItemId = (event: Pick<CalendarEvent, 'source' | 'id'>) => `${event.source}-${event.id}`;

const calendarEventPageItem = (event: CalendarEvent) =>
  pageItem('calendar_event', calendarEventItemId(event), `${event.title} (${event.start_time})`);

/** The Day page: its events, tasks and important mails, by title only; the briefing card can be scrolled to. */
export const useDayPageContext = (events: CalendarEvent[], tasks: Task[], emails: Email[]) => {
  const navigate = useNavigate();
  usePageContext(
    {
      page: 'Day',
      title: 'Day',
      visible_items: [
        ...events.map(calendarEventPageItem),
        ...tasks.map((task) => pageItem('task', task.id, task.title)),
        ...emails.map(emailPageItem),
      ],
    },
    {
      page: 'day',
      path: '/day',
      sections: ['briefing'],
      items: {
        calendar_event: { highlight: true },
        email: {
          open: (id) => {
            navigate(`/emails?email=${id}`);
            return () => navigate('/day');
          },
          highlight: true,
        },
      },
    }
  );
};

/** Memory › About you and All facts: the listed facts' summaries (never their detail) and the search. */
export const useMemoryFactsPageContext = (facts: AgentMemoryFact[], search: string, includeArchived: boolean) =>
  usePageContextSection({
    filters: { search, include_archived: includeArchived },
    visible_items: facts.map((fact) => pageItem('memory_fact', fact.id, fact.summary)),
  });

type TopicFormField = 'title' | 'summary' | 'marker_keywords';

/** What the topic manager lets Janus drive (JAN-251): the filters, the open topic, and the "Add manual topic" form. */
export interface TopicPageControls {
  setStatus: (status: TopicStatus | 'all') => void;
  setSearch: (search: string) => void;
  select: (topicId: number | null) => void;
  form: Record<TopicFormField, [string, (value: string) => void]>;
}

const TOPIC_STATUS_FILTERS = ['active', 'candidate', 'snoozed', 'resolved', 'ignored', 'all'] as const;

const topicPageActions = (
  selected: { id: number } | undefined,
  status: string,
  search: string,
  controls: TopicPageControls
): PageActions => ({
  page: 'topics',
  filters: {
    status: { values: TOPIC_STATUS_FILTERS, get: () => status, set: (value) => controls.setStatus(value as TopicStatus | 'all') },
    search: { get: () => search, set: controls.setSearch },
  },
  items: {
    topic: {
      open: (id) => {
        const previous = selected?.id ?? null;
        controls.select(Number(id));
        return () => controls.select(previous);
      },
      highlight: true,
    },
  },
  forms: {
    'topic.create': {
      fields: ['title', 'summary', 'marker_keywords'],
      get: () => ({
        title: controls.form.title[0],
        summary: controls.form.summary[0],
        marker_keywords: controls.form.marker_keywords[0],
      }),
      prefill: (values) => {
        const { title, summary, marker_keywords: keywords } = controls.form;
        if (values.title !== undefined) title[1](values.title);
        if (values.summary !== undefined) summary[1](values.summary);
        if (values.marker_keywords !== undefined) keywords[1](values.marker_keywords);
      },
    },
  },
});

/** Memory › Topics: the listed topics, the open one, and the status filter and search. */
export const useTopicsPageContext = (
  topics: { id: number; title: string }[],
  selected: { id: number; title: string } | undefined,
  status: string,
  search: string,
  controls?: TopicPageControls
) =>
  usePageContextSection(
    {
      filters: { status, search },
      selection: selected ? pageItem('topic', selected.id, selected.title) : null,
      visible_items: topics.map((topic) => pageItem('topic', topic.id, topic.title)),
    },
    controls ? topicPageActions(selected, status, search, controls) : null
  );

const definitionItem = (definition: TriggerDefinition) =>
  pageItem(
    'trigger_definition',
    definition.id,
    `${definition.name} (${definition.kind}${definition.enabled ? '' : ', disabled'})`
  );

/** What the trigger definitions list lets Janus drive (JAN-251): the expanded definition and finished follow-ups. */
export interface TriggerDefinitionControls {
  expanded: [number | null, (definitionId: number | null) => void];
  setShowFinished: (show: boolean) => void;
}

const triggerDefinitionActions = (showFinished: boolean, controls: TriggerDefinitionControls): PageActions => ({
  page: 'triggers',
  sections: ['trigger_definitions'],
  filters: {
    show_finished: {
      values: ['true', 'false'],
      get: () => String(showFinished),
      set: (value) => controls.setShowFinished(value === 'true'),
    },
  },
  items: {
    trigger_definition: {
      // Opening a definition expands its runs, like its "Runs" button.
      open: (id) => {
        const [previous, setExpanded] = controls.expanded;
        setExpanded(Number(id));
        return () => setExpanded(previous);
      },
      highlight: true,
    },
  },
});

/** Settings › Triggers: the listed definitions by name and activation, and the open one. */
export const useTriggerDefinitionsPageContext = (
  definitions: TriggerDefinition[],
  openId: number | null | undefined,
  showFinished: boolean,
  controls?: TriggerDefinitionControls
) => {
  const open = definitions.find((definition) => definition.id === openId);
  usePageContextSection(
    {
      filters: { show_finished: showFinished },
      selection: open ? definitionItem(open) : null,
      visible_items: definitions.map(definitionItem),
    },
    controls ? triggerDefinitionActions(showFinished, controls) : null
  );
};
