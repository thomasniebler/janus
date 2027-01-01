import type { QueryClient } from '@tanstack/react-query';
import type { Meta, StoryObj } from '@storybook/react';
import { expect, userEvent, within } from 'storybook/test';
import { pushApi, type PushSubscriptionInfo } from '../../lib/pushApi';
import { PushPermissionError, type PushBrowser, type PushSupport } from '../../lib/webPush';
import { neverResolving, withApiOverride, withQueryData } from '../../test/storybookQueryClient';
import { PushNotificationsSettings } from './PushNotificationsSettings';

const THIS_ENDPOINT = 'https://web.push.apple.com/this-device';

const fakeBrowser = (support: PushSupport, overrides: Partial<PushBrowser> = {}): PushBrowser => ({
  support: () => support,
  currentEndpoint: async () => null,
  subscribe: async () => ({
    endpoint: THIS_ENDPOINT,
    keys: { p256dh: 'key', auth: 'auth' },
  }),
  unsubscribe: async () => undefined,
  defaultName: () => 'iPhone',
  ...overrides,
});

const iphone: PushSubscriptionInfo = {
  id: 2,
  name: 'iPhone',
  endpoint: THIS_ENDPOINT,
  created_at: '2026-12-10T09:00:00Z',
  last_success_at: '2026-12-13T07:12:00Z',
  last_error: null,
};
const laptop: PushSubscriptionInfo = {
  id: 1,
  name: 'Linux PC',
  endpoint: 'https://fcm.googleapis.com/fcm/send/laptop',
  created_at: '2026-12-01T18:30:00Z',
  last_success_at: null,
  last_error: 'push service answered 403',
};

const seed =
  (subscriptions: PushSubscriptionInfo[], endpoint: string | null = null) =>
  (queryClient: QueryClient) => {
    queryClient.setQueryData(['push', 'subscriptions'], subscriptions);
    queryClient.setQueryData(['push', 'config'], { public_key: 'BPublicKey' });
    queryClient.setQueryData(['push', 'endpoint'], endpoint);
    queryClient.setQueryData(['push', 'preferences'], {
      replies: true,
      questions: true,
      tasks: true,
      mail: false,
      remind: true,
      quiet_start_hour: 22,
      quiet_end_hour: 7,
      daily_limit: 30,
      timezone: 'Europe/Berlin',
    });
  };

const response = <T,>(data: T) => ({
  data,
  status: 200,
  statusText: 'OK',
  headers: {},
  config: {} as never,
});

const meta = {
  title: 'Features/PushNotificationsSettings',
  component: PushNotificationsSettings,
  args: { browser: fakeBrowser('ready') },
} satisfies Meta<typeof PushNotificationsSettings>;

export default meta;

type Story = StoryObj<typeof meta>;

/** A browser that can subscribe, with notifications still off. */
export const Off: Story = {
  decorators: [withQueryData(seed([]))],
};

/** This device is on; another one has a delivery problem. */
export const OnForThisDevice: Story = {
  decorators: [withQueryData(seed([iphone, laptop], THIS_ENDPOINT))],
};

/** Other devices are registered, this one is not. */
export const OnElsewhere: Story = {
  decorators: [withQueryData(seed([laptop]))],
};

/** Safari on an iPhone, not yet added to the Home Screen. */
export const NeedsInstall: Story = {
  args: { browser: fakeBrowser('needs-install') },
  decorators: [withQueryData(seed([]))],
};

export const Unsupported: Story = {
  args: { browser: fakeBrowser('unsupported') },
  decorators: [withQueryData(seed([laptop]))],
};

/** The user, or the browser's settings, refused the permission prompt. */
export const PermissionDenied: Story = {
  args: {
    browser: fakeBrowser('ready', {
      subscribe: () => Promise.reject(new PushPermissionError()),
    }),
  },
  decorators: [withQueryData(seed([]))],
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await userEvent.click(await canvas.findByRole('button', { name: 'Turn on notifications' }));
    await expect(await canvas.findByText(/Notifications are blocked for Janus/)).toBeInTheDocument();
  },
};

export const TestFailed: Story = {
  decorators: [
    withQueryData(seed([iphone], THIS_ENDPOINT)),
    withApiOverride(pushApi, 'test', async () => response({ ok: false, error: 'push service answered 403' })),
  ],
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await userEvent.click(await canvas.findByRole('button', { name: 'Send test to iPhone' }));
    await expect(await canvas.findByText(/The test notification failed/)).toBeInTheDocument();
  },
};

export const Loading: Story = {
  decorators: [withQueryData(), withApiOverride(pushApi, 'list', () => neverResolving())],
};

export const LoadFailed: Story = {
  decorators: [withQueryData(), withApiOverride(pushApi, 'list', () => Promise.reject(new Error('Network error')))],
};
