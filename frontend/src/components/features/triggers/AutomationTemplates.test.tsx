import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { automationTemplatesApi, type AutomationTemplate } from '../../../automationTemplatesApi';
import { AutomationTemplates } from './AutomationTemplates';
import { triggerProposalQueryKey } from './triggerProposalCount';

const template = (overrides: Partial<AutomationTemplate> = {}): AutomationTemplate => ({
  id: 'unanswered-mail',
  name: 'Follow up on unanswered mail',
  summary: 'Every weekday morning Janus looks for mail that waits for an answer. It never sends mail itself.',
  objective: 'Call list_waiting_mail.',
  kind: 'schedule',
  schedule: { type: 'daily', time: '08:00', days: [0, 1, 2, 3, 4] },
  event_type: null,
  tools: [
    { id: 'mail', name: 'Read mail', allowed: true },
    { id: 'memory', name: 'Memory', allowed: true },
  ],
  definition_id: null,
  status: null,
  ...overrides,
});

beforeEach(() => {
  vi.spyOn(automationTemplatesApi, 'list');
  vi.spyOn(automationTemplatesApi, 'use');
});
afterEach(() => vi.restoreAllMocks());

const renderCard = () => {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  const invalidated = vi.spyOn(queryClient, 'invalidateQueries');
  render(
    <QueryClientProvider client={queryClient}>
      <AutomationTemplates />
    </QueryClientProvider>,
  );
  return invalidated;
};

describe('AutomationTemplates', () => {
  it('shows nothing while no template fits the connections', async () => {
    vi.mocked(automationTemplatesApi.list).mockResolvedValue([]);
    renderCard();
    await waitFor(() => expect(automationTemplatesApi.list).toHaveBeenCalled());
    expect(screen.queryByTestId('automation-templates')).not.toBeInTheDocument();
  });

  it('lists the templates on demand, with when they run and what they use', async () => {
    vi.mocked(automationTemplatesApi.list).mockResolvedValue([
      template(),
      template({ id: 'calendar-clash', name: 'Warn me about calendar clashes', kind: 'event', schedule: null, event_type: 'planner.calendar_event_created' }),
    ]);
    renderCard();

    await userEvent.click(await screen.findByRole('button', { name: 'Show 2' }));

    const mail = screen.getByTestId('automation-template-unanswered-mail');
    expect(mail).toHaveTextContent('Runs at 08:00 (Mon, Tue, Wed, Thu, Fri)');
    expect(mail).toHaveTextContent('Tools: Read mail, Memory.');
    expect(mail).toHaveTextContent('It never sends mail itself.');
    expect(screen.getByTestId('automation-template-calendar-clash')).toHaveTextContent('Runs when a new calendar event appears');
  });

  it('adds a template to the suggested automations and refreshes them', async () => {
    vi.mocked(automationTemplatesApi.list).mockResolvedValue([template()]);
    vi.mocked(automationTemplatesApi.use).mockResolvedValue({ id: 7 });
    const invalidated = renderCard();
    await userEvent.click(await screen.findByRole('button', { name: 'Show 1' }));

    await userEvent.click(screen.getByRole('button', { name: 'Use the template Follow up on unanswered mail' }));

    expect(automationTemplatesApi.use).toHaveBeenCalledWith('unanswered-mail');
    await waitFor(() => expect(invalidated).toHaveBeenCalledWith({ queryKey: triggerProposalQueryKey }));
  });

  it('says where a template in use is, instead of offering it again', async () => {
    vi.mocked(automationTemplatesApi.list).mockResolvedValue([
      template({ definition_id: 7, status: 'proposed' }),
      template({ id: 'week-ahead', name: 'The week ahead', definition_id: 8, status: 'approved' }),
    ]);
    renderCard();
    await userEvent.click(await screen.findByRole('button', { name: 'Show 2' }));

    expect(screen.getByTestId('automation-template-unanswered-mail')).toHaveTextContent('Waits for your review under Suggested automations');
    expect(screen.getByTestId('automation-template-week-ahead')).toHaveTextContent('In use');
    expect(screen.queryByRole('button', { name: /^Use the template/ })).not.toBeInTheDocument();
  });

  it('names the tools the user switched off, which the review card will ask about', async () => {
    vi.mocked(automationTemplatesApi.list).mockResolvedValue([template({ tools: [{ id: 'memory', name: 'Memory', allowed: false }] })]);
    renderCard();
    await userEvent.click(await screen.findByRole('button', { name: 'Show 1' }));
    expect(screen.getByTestId('automation-template-unanswered-mail')).toHaveTextContent('You switched off for automations: Memory.');
  });

  it('shows why the server refused', async () => {
    vi.mocked(automationTemplatesApi.list).mockResolvedValue([template()]);
    vi.mocked(automationTemplatesApi.use).mockRejectedValue({ response: { data: { detail: 'you already have this automation (#7, proposed)' } } });
    renderCard();
    await userEvent.click(await screen.findByRole('button', { name: 'Show 1' }));

    await userEvent.click(screen.getByRole('button', { name: /^Use the template/ }));

    expect(await screen.findByRole('alert')).toHaveTextContent('you already have this automation');
  });
});
