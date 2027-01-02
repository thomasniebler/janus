import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';
import { suggestionCountsQueryKey } from '../components/features/suggestionCounts';
import MemoryPage from './MemoryPage';

// The proposals card asks for its own list.
vi.mock('../lib/memoryProposalsApi', () => ({ memoryProposalsKey: ['memory-facts', 'proposals'], memoryProposalsApi: { list: vi.fn(async () => ({ data: [] })), answer: vi.fn() } }));
vi.mock('../components/features/memory/AboutYou', () => ({
  AboutYou: () => <div>Mock about you</div>,
}));

vi.mock('../components/features/MemoryManager', () => ({
  MemoryManager: () => <div>Mock memory manager</div>,
}));

vi.mock('../components/features/TopicManager', () => ({
  TopicManager: () => <div>Mock topic manager</div>,
}));

vi.mock('../components/features/KnowledgeGraphManager', () => ({
  KnowledgeGraphManager: () => <div>Mock knowledge graph</div>,
}));

vi.mock('../components/features/KnowledgeSourcesManager', () => ({
  KnowledgeSourcesManager: () => <div>Mock knowledge sources</div>,
}));

vi.mock('../components/features/YearInReview', () => ({
  YearInReview: () => <div>Mock year in review</div>,
}));

vi.mock('../components/features/RuleManager', () => ({
  RuleManager: () => <div>Mock rule manager</div>,
}));

vi.mock('../components/features/SkillManager', () => ({
  SkillManager: ({ isAdmin }: { isAdmin: boolean }) => <div>Mock skills, {isAdmin ? 'admin' : 'member'}</div>,
}));

const renderPage = (initialEntry: string = '/memory', waiting: { wiki?: number; knowledge?: number; skills?: number } = {}) => {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false, staleTime: Infinity } } });
  queryClient.setQueryData(suggestionCountsQueryKey, { planner: 0, skills: 0, character: 0, wiki: 0, knowledge: 0, ...waiting });
  queryClient.setQueryData(['me'], { is_admin: true });
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={[initialEntry]}>
        <MemoryPage />
      </MemoryRouter>
    </QueryClientProvider>
  );
};

describe('MemoryPage', () => {
  it('numbers the sections with suggestions and shows Knowledge while something waits there', () => {
    renderPage('/memory', { wiki: 1, knowledge: 3, skills: 2 });

    const badge = (section: RegExp) => within(screen.getByRole('tab', { name: section })).getByTestId('nav-badge');
    expect(badge(/topics/i)).toHaveAccessibleName('1 suggested wiki change');
    expect(badge(/skills/i)).toHaveAccessibleName('2 suggested skills');
    expect(badge(/knowledge/i)).toHaveAccessibleName('3 possible duplicates in Knowledge');
    expect(screen.getAllByTestId('nav-badge')).toHaveLength(3);
  });

  it('renders the topics section when selected from the section nav', async () => {
    renderPage();
    const user = userEvent.setup();

    expect(screen.getByText('Mock about you')).toBeInTheDocument();

    await user.click(screen.getByRole('tab', { name: /topics/i }));

    expect(screen.getByText('Mock topic manager')).toBeInTheDocument();
    expect(screen.queryByText('Mock about you')).not.toBeInTheDocument();
  });

  it('restores the topics section from the query string', () => {
    renderPage('/memory?tab=topics');

    expect(screen.getByText('Mock topic manager')).toBeInTheDocument();
    expect(screen.queryByText('Mock about you')).not.toBeInTheDocument();
  });

  it('opens the documents section from the section nav', async () => {
    renderPage();
    await userEvent.setup().click(screen.getByRole('tab', { name: /documents/i }));
    expect(screen.getByText('Mock knowledge sources')).toBeInTheDocument();
  });

  it('restores the documents section from the query string', () => {
    renderPage('/memory?tab=documents');
    expect(screen.getByText('Mock knowledge sources')).toBeInTheDocument();
  });

  it('opens and restores the year in review', async () => {
    const { unmount } = renderPage();
    await userEvent.setup().click(screen.getByRole('tab', { name: 'Year in Review' }));
    expect(screen.getByText('Mock year in review')).toBeInTheDocument();
    unmount();
    renderPage('/memory?tab=review');
    expect(screen.getByText('Mock year in review')).toBeInTheDocument();
  });

  it('opens and restores the knowledge section', async () => {
    renderPage('/memory?tab=knowledge');
    expect(screen.getByText('Mock knowledge graph')).toBeInTheDocument();
  });

  it('opens the skills with the rights of the user', () => {
    renderPage('/memory?tab=skills');
    expect(screen.getByText('Mock skills, admin')).toBeInTheDocument();
  });

  it('opens the topics for an old link to the wiki tab', () => {
    renderPage('/memory?tab=wiki');
    expect(screen.getByText('Mock topic manager')).toBeInTheDocument();
  });

  it('shows the lesser pages in the tab row only while they are open', async () => {
    renderPage('/memory?tab=facts');
    expect(screen.getByText('Mock memory manager')).toBeInTheDocument();
    expect(screen.getByRole('tab', { name: 'All facts' })).toHaveAttribute('aria-selected', 'true');
    await userEvent.setup().click(screen.getByRole('tab', { name: 'About you' }));
    expect(screen.queryByRole('tab', { name: 'All facts' })).not.toBeInTheDocument();
  });
});
