import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';
import { authApi, connectionsApi } from '../api';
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

  it('asks for the login code only after the server said the password was right, then sends both', async () => {
    vi.mocked(connectionsApi.getSignInOptions).mockResolvedValue({ data: { google: false } } as never);
    const refusal = Object.assign(new Error('401'), {
      isAxiosError: true,
      response: { data: { detail: 'login_code_required' } },
    });
    vi.mocked(authApi.login).mockReset().mockRejectedValueOnce(refusal).mockResolvedValueOnce({} as never);
    show();

    expect(screen.queryByLabelText('Login code')).not.toBeInTheDocument();
    await userEvent.type(screen.getByLabelText('Username'), 'owner');
    await userEvent.type(screen.getByLabelText('Password'), 'secret');
    await userEvent.click(screen.getByRole('button', { name: 'Sign in' }));

    await userEvent.type(await screen.findByLabelText('Login code'), '123456');
    expect(screen.queryByText('login_code_required')).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Sign in' }));

    await waitFor(() => expect(authApi.login).toHaveBeenCalledTimes(2));
    expect(vi.mocked(authApi.login).mock.calls.map(([sent]) => sent)).toEqual([
      { username: 'owner', password: 'secret', code: undefined },
      { username: 'owner', password: 'secret', code: '123456' },
    ]);
  });
});
