import { fireEvent, render, screen } from '@testing-library/react';
import type React from 'react';
import { useState } from 'react';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it } from 'vitest';

import { createPageContextStore, PageContextStoreContext, type PageContextStore } from '../contexts/pageContext';
import { pageItem } from '../lib/pageContext';
import type { CalendarEvent, Email } from '../types';
import { calendarEventItemId, emailPageItem, useDayPageContext } from './pageContextSections';
import { usePageContext, usePageContextSection } from './usePageContext';

const withStore = (store: PageContextStore, route: string, children: React.ReactNode) => (
  <MemoryRouter initialEntries={[route]}>
    <PageContextStoreContext.Provider value={store}>{children}</PageContextStoreContext.Provider>
  </MemoryRouter>
);

const Page = ({ children }: { children?: React.ReactNode }) => {
  usePageContext({ page: 'Memory › Topics', title: 'Memory', filters: { tab: 'topics' } });
  return <>{children}</>;
};

const Section = () => {
  usePageContextSection({
    filters: { status: 'active' },
    selection: pageItem('topic', 4, 'Kitchen renovation'),
    visible_items: [pageItem('topic', 4, 'Kitchen renovation'), pageItem('topic', 5, 'Taxes')],
  });
  return null;
};

describe('usePageContext (JAN-250)', () => {
  it('merges the page snapshot with its sections and adds the route', () => {
    const store = createPageContextStore();
    render(
      withStore(
        store,
        '/memory?tab=topics',
        <Page>
          <Section />
        </Page>
      )
    );

    expect(store.current('/memory', '?tab=topics')).toEqual({
      page: 'Memory › Topics',
      route: '/memory?tab=topics',
      title: 'Memory',
      filters: { tab: 'topics', status: 'active' },
      selection: { type: 'topic', id: 4, label: 'Kitchen renovation' },
      visible_items: [
        { type: 'topic', id: 4, label: 'Kitchen renovation' },
        { type: 'topic', id: 5, label: 'Taxes' },
      ],
    });
  });

  it('falls back to the route when the published page belongs to another path or is gone', () => {
    const store = createPageContextStore();
    const { unmount } = render(withStore(store, '/memory', <Page />));

    expect(store.current('/emails', '')).toEqual({ page: 'Emails', route: '/emails' });
    unmount();
    expect(store.current('/memory', '')).toEqual({ page: 'Memory', route: '/memory' });
  });

  it('republishes when what the page shows changes', () => {
    const store = createPageContextStore();
    const Filtered = () => {
      const [filter, setFilter] = useState('all');
      usePageContext({ page: 'Emails', filters: { priority: filter } });
      return <button onClick={() => setFilter('spam')}>spam</button>;
    };
    render(withStore(store, '/emails', <Filtered />));
    expect(store.current('/emails', '').filters).toEqual({ priority: 'all' });

    fireEvent.click(screen.getByRole('button', { name: 'spam' }));
    expect(store.current('/emails', '').filters).toEqual({ priority: 'spam' });
  });
});

describe('page snapshots carry labels, not content', () => {
  it('labels an email by subject and sender only', () => {
    const email = {
      id: 3,
      subject: 'Invoice',
      sender: 'billing@example.com',
      snippet: 'SECRET SNIPPET',
      body: 'SECRET BODY',
    } as Email;

    expect(emailPageItem(email)).toEqual({ type: 'email', id: 3, label: 'Invoice — from billing@example.com' });
  });

  it('lists the Day page by titles and qualifies calendar event ids by source', () => {
    const store = createPageContextStore();
    const events = [
      { id: 5, source: 'planner', title: 'Standup', start_time: '2026-10-05T09:00:00Z' },
      { id: 5, source: 'google', title: 'Dentist', start_time: '2026-10-05T11:00:00Z' },
    ] as CalendarEvent[];
    const mail = { id: 3, subject: 'Invoice', sender: 'billing@example.com', snippet: 'SECRET TEXT' } as Email;
    const Day = () => {
      useDayPageContext(events, [{ id: 1, title: 'Slides' } as never], [mail]);
      return null;
    };
    render(withStore(store, '/day', <Day />));

    const snapshot = store.current('/day', '');
    const ids = snapshot.visible_items?.map((item) => item.id);
    // Planner-owned and imported events allocate ids independently.
    expect(ids).toEqual(['planner-5', 'google-5', 1, 3]);
    expect(events.map(calendarEventItemId)).toEqual(['planner-5', 'google-5']);
    expect(JSON.stringify(snapshot)).not.toContain('SECRET');
  });
});
