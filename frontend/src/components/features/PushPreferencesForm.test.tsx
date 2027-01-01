import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { pushApi } from '../../lib/pushApi';
import { PushPreferencesForm } from './PushPreferencesForm';

vi.mock('../../lib/pushApi', async (importOriginal) => {
  const { mockApiModule } = await import('../../test/apiMock');
  return mockApiModule(importOriginal);
});

const stored = {
  replies: true,
  questions: true,
  tasks: true,
  mail: true,
  remind: true,
  quiet_start_hour: 22,
  quiet_end_hour: 7,
  daily_limit: 30,
  timezone: 'Europe/Berlin',
};

const renderForm = () =>
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <PushPreferencesForm />
    </QueryClientProvider>,
  );

describe('PushPreferencesForm', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(pushApi.preferences).mockResolvedValue({ data: stored } as never);
    vi.mocked(pushApi.updatePreferences).mockImplementation((async (body: unknown) => ({ data: body })) as never);
  });

  it('saves a switch at once and keeps the other settings', async () => {
    renderForm();
    const mail = await screen.findByRole('checkbox', { name: 'Important mail' });
    await userEvent.click(mail);
    await waitFor(() => expect(mail).not.toBeChecked());
    expect(pushApi.updatePreferences).toHaveBeenCalledWith({ ...stored, mail: false });
  });

  it('changes the quiet hours and says when there are none', async () => {
    renderForm();
    expect(await screen.findByText(/Europe\/Berlin time/)).toBeInTheDocument();
    await userEvent.selectOptions(screen.getByLabelText('Quiet until'), '22:00');
    expect(await screen.findByText(/No quiet time/)).toBeInTheDocument();
    expect(pushApi.updatePreferences).toHaveBeenCalledWith({ ...stored, quiet_end_hour: 22 });
  });

  it('changes the most notifications of a day', async () => {
    renderForm();
    await userEvent.selectOptions(await screen.findByLabelText('At most per day'), 'No limit');
    await waitFor(() => expect(pushApi.updatePreferences).toHaveBeenCalledWith({ ...stored, daily_limit: 0 }));
    expect(screen.getByText(/also hold for Telegram and WhatsApp/)).toBeInTheDocument();
  });

  it('goes back to the stored value when saving fails', async () => {
    vi.mocked(pushApi.updatePreferences).mockRejectedValue(new Error('offline'));
    renderForm();
    const remind = await screen.findByRole('checkbox', { name: 'Keep reminding me' });
    await userEvent.click(remind);
    expect(await screen.findByRole('alert')).toHaveTextContent('Could not save the change.');
    expect(remind).toBeChecked();
  });

  it('says so when the settings cannot be loaded', async () => {
    vi.mocked(pushApi.preferences).mockRejectedValue(new Error('offline'));
    renderForm();
    expect(await screen.findByRole('alert')).toHaveTextContent('Could not load what you are notified about.');
  });
});
