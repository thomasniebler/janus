import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import { relevantMailApi } from '../../../lib/relevantMailApi';
import { waitingMailApi } from '../../../lib/waitingMailApi';
import { email, sentMail } from './dayFixtures';
import { DayWaiting } from './DayWaiting';

vi.mock('../../../lib/waitingMailApi', () => ({ waitingMailApi: { get: vi.fn(), stopWaiting: vi.fn() } }));
vi.mock('../../../lib/relevantMailApi', () => ({ relevantMailApi: { get: vi.fn(), open: vi.fn(), skip: vi.fn() } }));

const response = <T,>(data: T) => ({ data }) as never;

describe('DayWaiting', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(waitingMailApi.get).mockResolvedValue(
      response({ for_me: [email(4, 'Dr. White <practice@example.org>', 'Your appointment')], for_them: [sentMail(7, 'Quote for the roof')] })
    );
    vi.mocked(waitingMailApi.stopWaiting).mockResolvedValue(response(undefined));
    vi.mocked(relevantMailApi.skip).mockResolvedValue(response(undefined));
  });

  it('takes a line off the list on either button and loads the list again', async () => {
    render(
      <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
        <MemoryRouter>
          <DayWaiting />
        </MemoryRouter>
      </QueryClientProvider>
    );

    await userEvent.click(await screen.findByRole('button', { name: 'Stop waiting for Quote for the roof' }));
    await waitFor(() => expect(waitingMailApi.stopWaiting).toHaveBeenCalledWith(7));
    await waitFor(() => expect(waitingMailApi.get).toHaveBeenCalledTimes(2));

    await userEvent.click(screen.getByRole('button', { name: 'Skip Your appointment' }));
    await waitFor(() => expect(relevantMailApi.skip).toHaveBeenCalledWith(4));
    await waitFor(() => expect(waitingMailApi.get).toHaveBeenCalledTimes(3));
  });
});
