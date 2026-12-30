import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { completedTaskDetail, taskPage, taskSummarySample } from '../components/features/tasks/taskFixtures';
import { triggerProposalCountQueryKey } from '../components/features/triggers/triggerProposalCount';
import { runtimeTaskApi } from '../lib/runtimeTasks';
import AutomationsPage from './AutomationsPage';

vi.mock('../components/features/RuntimeTriggerManager', () => ({ RuntimeTriggerManager: () => <div>Mock automations</div> }));
vi.mock('../components/features/BriefingTab', () => ({ BriefingTab: () => <div>Mock briefing settings</div> }));

const renderPage = (url: string, openProposals = 0) => {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false, staleTime: Infinity } } });
  client.setQueryData(triggerProposalCountQueryKey, { open: openProposals });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[url]}>
        <AutomationsPage />
      </MemoryRouter>
    </QueryClientProvider>
  );
};

describe('AutomationsPage', () => {
  beforeEach(() => {
    vi.spyOn(runtimeTaskApi, 'list').mockResolvedValue({ data: taskPage(taskSummarySample) } as never);
  });
  afterEach(() => vi.restoreAllMocks());

  it('opens on the automations and reaches the runs and the briefing by tab', async () => {
    renderPage('/automations');
    expect(screen.getByRole('heading', { name: 'Automations', level: 1 })).toBeInTheDocument();
    expect(screen.getByText('Mock automations')).toBeInTheDocument();

    await userEvent.click(screen.getByRole('tab', { name: 'Daily briefing' }));
    expect(screen.getByText('Mock briefing settings')).toBeInTheDocument();

    await userEvent.click(screen.getByRole('tab', { name: 'Runs' }));
    expect(await screen.findAllByTestId('task-row')).toHaveLength(4);
    expect(screen.queryByText('Mock automations')).not.toBeInTheDocument();
  });

  it('falls back to the automations for an unknown tab', () => {
    renderPage('/automations?tab=nope');
    expect(screen.getByText('Mock automations')).toBeInTheDocument();
  });

  it('counts the suggested automations on their tab', () => {
    renderPage('/automations?tab=runs', 2);
    expect(screen.getByLabelText('2 suggested automations awaiting review')).toBeInTheDocument();
  });

  it('links the user guide from the help', async () => {
    renderPage('/automations');
    await userEvent.click(screen.getByRole('button', { name: 'Help: Automations' }));
    expect(screen.getByRole('link', { name: /read the documentation/i })).toHaveAttribute('href', '/docs/runtime-triggers');
  });

  it('asks to pick a run when none is selected', async () => {
    const detail = vi.spyOn(runtimeTaskApi, 'detail');
    renderPage('/automations?tab=runs');
    expect(screen.getByText(/Select a run to see its steps/)).toBeInTheDocument();
    expect(await screen.findAllByTestId('task-row')).toHaveLength(4);
    expect(detail).not.toHaveBeenCalled();
  });

  it('opens the run named in the URL', async () => {
    const detail = vi.spyOn(runtimeTaskApi, 'detail').mockResolvedValue({ data: completedTaskDetail } as never);
    renderPage('/automations?tab=runs&kind=trigger&task=run-weekly');
    expect(await screen.findByTestId('task-detail')).toBeInTheDocument();
    expect(detail).toHaveBeenCalledWith({ kind: 'trigger', ref_id: 'run-weekly' });
  });
});
