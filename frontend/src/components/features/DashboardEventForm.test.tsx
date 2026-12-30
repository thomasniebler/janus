import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { expect, it, vi } from 'vitest';

import { plannerApi } from '../../api';
import { EVENT_CALENDARS_KEY } from '../../lib/eventCalendars';
import { eventCalendars } from './planner/eventCalendarFixtures';
import { DashboardEventForm } from './DashboardEventForm';

vi.mock('../../api', async (importOriginal) => {
  const { mockApiModule } = await import('../../test/apiMock');
  return mockApiModule(importOriginal);
});

it('adds the event to the shown calendar, clears the form, and says when it failed', async () => {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false, staleTime: Infinity } } });
  queryClient.setQueryData(EVENT_CALENDARS_KEY, eventCalendars('family'));
  vi.mocked(plannerApi.createLocalEvent).mockRejectedValueOnce(new Error('offline')).mockResolvedValueOnce({} as never);
  const user = userEvent.setup();
  render(<QueryClientProvider client={queryClient}><DashboardEventForm /></QueryClientProvider>);

  const title = screen.getByPlaceholderText('Add an event');
  await user.type(title, 'Zoo');
  await user.type(screen.getByLabelText('Event start'), '2027-01-02T12:00');
  expect(screen.getByLabelText('Calendar for the event')).toHaveDisplayValue('Calendar: Family');
  await user.click(screen.getByRole('button', { name: 'Add event' }));
  expect(await screen.findByRole('alert')).toHaveTextContent('That could not be saved.');
  expect(title).toHaveValue('Zoo');

  await user.click(screen.getByRole('button', { name: 'Add event' }));
  await waitFor(() => expect(title).toHaveValue(''));
  expect(vi.mocked(plannerApi.createLocalEvent).mock.lastCall?.[0]).toMatchObject({ title: 'Zoo', calendar_id: 'family' });
  expect(screen.queryByRole('alert')).not.toBeInTheDocument();
});
