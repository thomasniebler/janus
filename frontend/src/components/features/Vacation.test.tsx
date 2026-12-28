import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { vacationApi, type VacationStatus } from '../../lib/vacationApi';
import { vacationActive, vacationOff, vacationPeriod, vacationProposed } from '../../test/vacationFixtures';
import { VacationBanner } from './VacationBanner';
import { VacationSettings } from './VacationSettings';

vi.mock('../../lib/vacationApi', async (importOriginal) => {
  const { mockApiModule } = await import('../../test/apiMock');
  return mockApiModule(importOriginal);
});

const answer = (data: VacationStatus) => ({ data }) as never;

const renderWith = (element: React.ReactElement) =>
  render(
    <QueryClientProvider
      client={new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } })}
    >
      <MemoryRouter>{element}</MemoryRouter>
    </QueryClientProvider>,
  );

beforeEach(() => {
  vi.clearAllMocks();
  vi.mocked(vacationApi.get).mockResolvedValue(answer(vacationOff));
});

describe('VacationSettings', () => {
  it('plans a vacation on the clock of this browser', async () => {
    vi.mocked(vacationApi.plan).mockResolvedValue(
      answer({ ...vacationOff, current: { ...vacationPeriod, phase: 'planned' } }),
    );
    renderWith(<VacationSettings />);
    const user = userEvent.setup();

    expect(await screen.findByRole('button', { name: 'Plan vacation' })).toBeDisabled();
    await user.type(screen.getByLabelText('First day away'), '2026-08-03');
    await user.type(screen.getByLabelText('Last day away'), '2026-08-14');
    await user.click(screen.getByRole('button', { name: 'Plan vacation' }));

    expect(vacationApi.plan).toHaveBeenCalledWith({
      start_date: '2026-08-03',
      end_date: '2026-08-14',
      timezone: Intl.DateTimeFormat().resolvedOptions().timeZone,
    });
    expect(await screen.findByText(/^Planned:/)).toBeInTheDocument();
    expect(screen.getByRole('status')).toHaveTextContent('Vacation mode updated.');
  });

  it('extends a running vacation but keeps its first day', async () => {
    vi.mocked(vacationApi.get).mockResolvedValue(answer(vacationActive));
    vi.mocked(vacationApi.reschedule).mockResolvedValue(answer(vacationActive));
    renderWith(<VacationSettings />);
    const user = userEvent.setup();

    expect(await screen.findByLabelText('First day away')).toBeDisabled();
    expect(screen.getByText('Held for your digest: 12 mails, 1 Teams message, 2 messages from Janus.')).toBeVisible();
    await user.clear(screen.getByLabelText('Last day away'));
    await user.type(screen.getByLabelText('Last day away'), '2026-08-16');
    await user.click(screen.getByRole('button', { name: 'Save dates' }));

    expect(vacationApi.reschedule).toHaveBeenCalledWith(1, { start_date: '2026-08-03', end_date: '2026-08-16' });
  });

  it('saves the VIP senders and shows why a change was refused', async () => {
    vi.mocked(vacationApi.saveVipSenders).mockRejectedValue(
      Object.assign(new Error('x'), { isAxiosError: true, response: { data: { detail: 'Not today.' } } }),
    );
    renderWith(<VacationSettings />);
    const user = userEvent.setup();

    await user.type(await screen.findByLabelText('VIP senders'), 'Mum');
    await user.click(screen.getByRole('button', { name: 'Save VIP senders' }));

    expect(vacationApi.saveVipSenders).toHaveBeenCalledWith('Mum');
    expect(await screen.findByRole('alert')).toHaveTextContent('Not today.');
    expect(screen.getByLabelText('VIP senders')).toHaveValue('Mum');
  });

  it('names what keeps alerts and sources from working', async () => {
    vi.mocked(vacationApi.get).mockResolvedValue(
      answer({
        ...vacationActive,
        alerts_ready: false,
        alerts_problem: 'whatsapp',
        teams_available: false,
        unreadable: ['calendar'],
      }),
    );
    renderWith(<VacationSettings />);

    expect(await screen.findByText(/turn on WhatsApp alerts/)).toBeVisible();
    expect(screen.getByText(/could not read your calendar/)).toBeVisible();
    // Without the server's Microsoft sign-in the page does not explain what Teams would need.
    expect(screen.queryByText(/Teams messages are not/)).not.toBeInTheDocument();
  });

  it('says when the status cannot be loaded', async () => {
    vi.mocked(vacationApi.get).mockRejectedValue(new Error('down'));
    renderWith(<VacationSettings />);
    expect(await screen.findByRole('alert')).toHaveTextContent('Could not load vacation mode.');
  });
});

describe('VacationBanner', () => {
  it('stays away without a vacation', async () => {
    renderWith(<VacationBanner />);
    await waitFor(() => expect(vacationApi.get).toHaveBeenCalled());
    expect(screen.queryByRole('region', { name: 'Vacation mode' })).not.toBeInTheDocument();
  });

  it('turns on a vacation found in the calendar', async () => {
    vi.mocked(vacationApi.get).mockResolvedValue(answer(vacationProposed));
    vi.mocked(vacationApi.confirm).mockResolvedValue(answer(vacationActive));
    renderWith(<VacationBanner />);
    const banner = await screen.findByRole('region', { name: 'Vacation mode' });
    expect(banner).toHaveTextContent('Urlaub Kroatien');

    await userEvent.click(within(banner).getByRole('button', { name: 'Turn on' }));
    expect(vacationApi.confirm).toHaveBeenCalledWith(2);
    expect(await screen.findByText(/Vacation mode is on until/)).toBeVisible();
  });

  it('asks before it ends a running vacation', async () => {
    vi.mocked(vacationApi.get).mockResolvedValue(answer(vacationActive));
    vi.mocked(vacationApi.end).mockResolvedValue(
      answer({ ...vacationActive, current: { ...vacationPeriod, phase: 'preparing_digest' } }),
    );
    renderWith(<VacationBanner />);
    await userEvent.click(await screen.findByRole('button', { name: 'End now' }));
    expect(vacationApi.end).not.toHaveBeenCalled();
    await userEvent.click(screen.getByRole('button', { name: 'End vacation' }));
    expect(vacationApi.end).toHaveBeenCalledWith(1);
    expect(await screen.findByText('Welcome back')).toBeVisible();
  });
});
