import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { pushApi } from '../../lib/pushApi';
import { PushPermissionError, type PushBrowser, type PushSupport } from '../../lib/webPush';
import { PushNotificationsSettings } from './PushNotificationsSettings';

vi.mock('../../lib/pushApi', async (importOriginal) => {
  const { mockApiModule } = await import('../../test/apiMock');
  return mockApiModule(importOriginal);
});

const ENDPOINT = 'https://web.push.apple.com/this-device';
const browserSubscription = {
  endpoint: ENDPOINT,
  keys: { p256dh: 'p256dh-key', auth: 'auth-secret' },
};
const stored = {
  id: 7,
  name: 'iPhone',
  endpoint: ENDPOINT,
  created_at: '2026-12-10T09:00:00Z',
  last_success_at: null,
  last_error: null,
};
const other = {
  ...stored,
  id: 8,
  name: 'Linux PC',
  endpoint: 'https://fcm.googleapis.com/fcm/send/laptop',
};

const fakeBrowser = (support: PushSupport = 'ready', endpoint: string | null = null) =>
  ({
    support: vi.fn(() => support),
    currentEndpoint: vi.fn(async () => endpoint),
    subscribe: vi.fn(async () => browserSubscription),
    unsubscribe: vi.fn(async () => undefined),
    defaultName: vi.fn(() => 'iPhone'),
  }) satisfies PushBrowser;

const renderComponent = (browser: PushBrowser) => {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <PushNotificationsSettings browser={browser} />
    </QueryClientProvider>,
  );
};

describe('PushNotificationsSettings', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(pushApi.config).mockResolvedValue({
      data: { public_key: 'BPublicKey' },
    } as never);
    vi.mocked(pushApi.list).mockResolvedValue({ data: [] } as never);
    vi.mocked(pushApi.remove).mockResolvedValue({ status: 204 } as never);
    vi.mocked(pushApi.preferences).mockReturnValue(new Promise(() => undefined) as never);
  });

  it('subscribes this browser with the server key and registers it under the device name', async () => {
    vi.mocked(pushApi.subscribe).mockResolvedValue({ data: stored } as never);
    const browser = fakeBrowser();
    renderComponent(browser);
    const user = userEvent.setup();

    const button = await screen.findByRole('button', {
      name: 'Turn on notifications',
    });
    await waitFor(() => expect(button).toBeEnabled());
    vi.mocked(pushApi.list).mockResolvedValue({ data: [stored] } as never);
    browser.currentEndpoint.mockResolvedValue(ENDPOINT);
    await user.click(button);

    await waitFor(() =>
      expect(pushApi.subscribe).toHaveBeenCalledWith({
        name: 'iPhone',
        ...browserSubscription,
      }),
    );
    expect(browser.subscribe).toHaveBeenCalledWith('BPublicKey');
    expect(await screen.findByText('Notifications are on for this device.')).toBeInTheDocument();
    expect(await screen.findByText('This device')).toBeInTheDocument();
    await waitFor(() =>
      expect(screen.queryByRole('button', { name: 'Turn on notifications' })).not.toBeInTheDocument(),
    );
  });

  it('explains a refused permission and registers nothing', async () => {
    const browser = fakeBrowser();
    browser.subscribe.mockRejectedValue(new PushPermissionError());
    renderComponent(browser);
    const user = userEvent.setup();

    const button = await screen.findByRole('button', {
      name: 'Turn on notifications',
    });
    await waitFor(() => expect(button).toBeEnabled());
    await user.click(button);

    expect(await screen.findByRole('alert')).toHaveTextContent(/Notifications are blocked for Janus/);
    expect(pushApi.subscribe).not.toHaveBeenCalled();
  });

  it('removing this device also drops the browser subscription; removing another does not', async () => {
    vi.mocked(pushApi.list).mockResolvedValue({
      data: [stored, other],
    } as never);
    const browser = fakeBrowser('ready', ENDPOINT);
    renderComponent(browser);
    const user = userEvent.setup();

    await screen.findByText('This device');
    await user.click(screen.getByRole('button', { name: 'Remove Linux PC' }));
    await waitFor(() => expect(pushApi.remove).toHaveBeenCalledWith(8));
    expect(browser.unsubscribe).not.toHaveBeenCalled();

    await user.click(screen.getByRole('button', { name: 'Remove iPhone' }));
    await waitFor(() => expect(pushApi.remove).toHaveBeenCalledWith(7));
    await waitFor(() => expect(browser.unsubscribe).toHaveBeenCalledTimes(1));
  });

  it('reports the outcome of a test notification', async () => {
    vi.mocked(pushApi.list).mockResolvedValue({ data: [stored] } as never);
    vi.mocked(pushApi.test).mockResolvedValueOnce({
      data: { ok: true, error: null },
    } as never);
    renderComponent(fakeBrowser('ready', ENDPOINT));
    const user = userEvent.setup();

    await user.click(await screen.findByRole('button', { name: 'Send test to iPhone' }));
    expect(await screen.findByText('Test notification sent.')).toBeInTheDocument();
    expect(pushApi.test).toHaveBeenCalledWith(7);

    vi.mocked(pushApi.test).mockResolvedValueOnce({
      data: { ok: false, error: 'push service answered 403' },
    } as never);
    await user.click(screen.getByRole('button', { name: 'Send test to iPhone' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('push service answered 403');
  });

  it('shows the Home Screen steps on an iPhone browser tab and offers no subscribe button', async () => {
    const browser = fakeBrowser('needs-install');
    renderComponent(browser);

    expect(await screen.findByText('Add Janus to your Home Screen first')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Turn on notifications' })).not.toBeInTheDocument();
    expect(pushApi.config).not.toHaveBeenCalled();
    expect(browser.currentEndpoint).not.toHaveBeenCalled();
  });

  it('still lists and manages other devices from a browser without push', async () => {
    vi.mocked(pushApi.list).mockResolvedValue({ data: [other] } as never);
    renderComponent(fakeBrowser('unsupported'));

    expect(await screen.findByText(/This browser cannot receive notifications/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Remove Linux PC' })).toBeInTheDocument();
    expect(screen.queryByText('This device')).not.toBeInTheDocument();
  });

  it('reports a failed load', async () => {
    vi.mocked(pushApi.list).mockRejectedValue(new Error('Network error'));
    renderComponent(fakeBrowser());

    expect(await screen.findByRole('alert')).toHaveTextContent('Could not load your notification devices.');
  });
});
