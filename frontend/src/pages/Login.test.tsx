import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';
import { connectionsApi } from '../api';
import Login from './Login';

vi.mock('../api', async (importOriginal) => {
  const { mockApiModule } = await import('../test/apiMock');
  return mockApiModule(importOriginal);
});

const show = () =>
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <MemoryRouter>
        <Login />
      </MemoryRouter>
    </QueryClientProvider>,
  );

describe('Login', () => {
  it('offers the Google sign-in when the server has a Google client', async () => {
    vi.mocked(connectionsApi.getSignInOptions).mockResolvedValue({ data: { google: true } } as never);
    show();

    expect(await screen.findByRole('button', { name: 'Sign in with Google' })).toBeInTheDocument();
  });

  it('shows only the password form without one', async () => {
    vi.mocked(connectionsApi.getSignInOptions).mockClear().mockResolvedValue({ data: { google: false } } as never);
    show();

    await waitFor(() => expect(connectionsApi.getSignInOptions).toHaveBeenCalled());
    expect(screen.getByRole('button', { name: 'Sign in' })).toBeInTheDocument();
    expect(screen.queryByText(/Google/)).not.toBeInTheDocument();
  });
});
