import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { eventCalendarsApi, type EventCalendars } from '../../../lib/eventCalendars';
import { eventCalendars } from './eventCalendarFixtures';
import { NewEventsCard } from './NewEventsCard';

const show = (served: EventCalendars) => {
  vi.spyOn(eventCalendarsApi, 'get').mockResolvedValue({ data: served } as never);
  return render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <NewEventsCard />
    </QueryClientProvider>
  );
};

afterEach(() => vi.restoreAllMocks());

describe('NewEventsCard', () => {
  it('saves the calendar for new events as soon as it is picked, and Janus itself as none', async () => {
    const choose = vi.spyOn(eventCalendarsApi, 'choose').mockResolvedValueOnce({ data: eventCalendars('family') } as never);
    const user = userEvent.setup();
    show(eventCalendars());
    const select = await screen.findByLabelText('New events go into');
    expect(select).toHaveDisplayValue('Only in Janus');

    await user.selectOptions(select, 'Family');
    await waitFor(() => expect(select).toBeEnabled());
    expect(select).toHaveDisplayValue('Family');

    choose.mockRejectedValueOnce(new Error('offline'));
    await user.selectOptions(select, 'Only in Janus');
    expect(choose.mock.calls.map(([calendarId]) => calendarId)).toEqual(['family', null]);
    expect(await screen.findByRole('alert')).toBeInTheDocument();
    expect(select).toHaveDisplayValue('Family');
  });

  it('is not there while Janus may not write to any calendar', async () => {
    const { container } = show({ default_id: null, calendars: [] });
    await waitFor(() => expect(eventCalendarsApi.get).toHaveBeenCalled());
    expect(container).toBeEmptyDOMElement();
  });
});
