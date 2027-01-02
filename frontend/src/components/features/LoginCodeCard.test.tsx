import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import { LoginCodeCard } from './LoginCodeCard';

const api = vi.hoisted(() => ({ status: vi.fn(), start: vi.fn(), confirm: vi.fn(), off: vi.fn() }));

vi.mock('../../lib/loginCodeApi', () => ({ loginCodeApi: api, loginCodeKey: ['login-code'] }));

const show = () =>
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <LoginCodeCard />
    </QueryClientProvider>
  );

describe('LoginCodeCard', () => {
  beforeEach(() => {
    Object.values(api).forEach((mock) => {
      mock.mockReset();
    });
  });

  it('sets the code up in three steps and shows the recovery codes once', async () => {
    api.status.mockResolvedValue({ enabled: false, recovery_codes_left: 0 });
    api.start.mockResolvedValue({ secret: 'ABCDEF', uri: 'otpauth://totp/Janus%3Aowner?secret=ABCDEF', qr: null });
    api.confirm.mockResolvedValue(['aaaaa-bbbbb', 'ccccc-ddddd']);
    show();

    await userEvent.type(await screen.findByLabelText('Your password'), 'secret');
    await userEvent.click(screen.getByRole('button', { name: 'Set up a login code' }));
    expect(api.start).toHaveBeenCalledWith('secret');

    expect(await screen.findByText('ABCDEF')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Open in my authenticator app' })).toHaveAttribute(
      'href',
      'otpauth://totp/Janus%3Aowner?secret=ABCDEF'
    );
    expect(screen.queryByRole('img')).not.toBeInTheDocument();
    api.status.mockResolvedValue({ enabled: true, recovery_codes_left: 2 });
    await userEvent.type(screen.getByLabelText('Code from the app'), '123456');
    await userEvent.click(screen.getByRole('button', { name: 'Switch the login code on' }));

    const codes = await screen.findByRole('list', { name: 'Recovery codes' });
    expect(codes).toHaveTextContent('aaaaa-bbbbb');
    expect(codes).toHaveTextContent('ccccc-ddddd');

    await userEvent.click(screen.getByRole('button', { name: 'I saved them' }));
    expect(await screen.findByText(/You have 2 recovery codes left/)).toBeInTheDocument();
    expect(screen.queryByText('aaaaa-bbbbb')).not.toBeInTheDocument();
  });

  it('shows the picture when the server can draw one', async () => {
    api.status.mockResolvedValue({ enabled: false, recovery_codes_left: 0 });
    api.start.mockResolvedValue({ secret: 'ABCDEF', uri: 'otpauth://x', qr: 'data:image/png;base64,AAAA' });
    show();

    await userEvent.type(await screen.findByLabelText('Your password'), 'secret');
    await userEvent.click(screen.getByRole('button', { name: 'Set up a login code' }));

    expect(await screen.findByRole('img', { name: 'QR code for your authenticator app' })).toHaveAttribute(
      'src',
      'data:image/png;base64,AAAA'
    );
  });

  it('says why a first code was refused and stays on the step', async () => {
    api.status.mockResolvedValue({ enabled: false, recovery_codes_left: 0 });
    api.start.mockResolvedValue({ secret: 'ABCDEF', uri: 'otpauth://x', qr: null });
    api.confirm.mockRejectedValue(new Error('That code is not right. Try the next one.'));
    show();

    await userEvent.type(await screen.findByLabelText('Your password'), 'secret');
    await userEvent.click(screen.getByRole('button', { name: 'Set up a login code' }));
    await userEvent.type(await screen.findByLabelText('Code from the app'), '000000');
    await userEvent.click(screen.getByRole('button', { name: 'Switch the login code on' }));

    expect(await screen.findByRole('alert')).toBeInTheDocument();
    expect(screen.getByText('ABCDEF')).toBeInTheDocument();
  });

  it('switches the code off with the password and a code', async () => {
    api.status.mockResolvedValue({ enabled: true, recovery_codes_left: 1 });
    api.off.mockResolvedValue({ enabled: false, recovery_codes_left: 0 });
    show();

    expect(await screen.findByText(/You have 1 recovery code left/)).toBeInTheDocument();
    const off = screen.getByRole('button', { name: 'Switch the login code off' });
    expect(off).toBeDisabled();
    await userEvent.type(screen.getByLabelText('Your password'), 'secret');
    await userEvent.type(screen.getByLabelText('Code from the app, or a recovery code'), 'aaaaa-bbbbb');
    api.status.mockResolvedValue({ enabled: false, recovery_codes_left: 0 });
    await userEvent.click(off);

    expect(api.off).toHaveBeenCalledWith('secret', 'aaaaa-bbbbb');
    expect(await screen.findByRole('button', { name: 'Set up a login code' })).toBeInTheDocument();
  });

  it('says so when the state cannot be loaded', async () => {
    api.status.mockRejectedValue(new Error('offline'));
    show();

    expect(await screen.findByRole('alert')).toBeInTheDocument();
    expect(screen.queryByRole('button')).not.toBeInTheDocument();
  });
});
