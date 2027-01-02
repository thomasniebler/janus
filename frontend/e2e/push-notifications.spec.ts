import { createECDH, randomBytes } from 'node:crypto';
import type { Page } from '@playwright/test';
import { expect, test } from './fixtures';

/**
 * Web Push (Settings -> Security -> Notifications): turning notifications on stores this browser's
 * subscription, the card recognizes it after a reload, and removing it clears both sides. The browser's
 * push service is faked (headless Chromium has none); the server side, including its checks of the
 * endpoint and keys, is real. The app shell itself must be installable: manifest and service worker.
 */
const fakeSubscription = () => ({
  // A push service host the server accepts, with real key material: an uncompressed P-256 point and 16 bytes.
  endpoint: `https://fcm.googleapis.com/fcm/send/e2e-${randomBytes(8).toString('hex')}`,
  keys: {
    p256dh: (() => {
      const ecdh = createECDH('prime256v1');
      ecdh.generateKeys();
      return ecdh.getPublicKey().toString('base64url');
    })(),
    auth: randomBytes(16).toString('base64url'),
  },
});

/** Replace the push APIs: the "subscription" lives in localStorage so it survives a reload, like a real one. */
const fakePushService = async (page: Page, subscription: ReturnType<typeof fakeSubscription>) => {
  await page.addInitScript((sub) => {
    const KEY = 'e2e-push-subscription';
    const current = () =>
      localStorage.getItem(KEY)
        ? {
            endpoint: sub.endpoint,
            toJSON: () => sub,
            unsubscribe: async () => {
              localStorage.removeItem(KEY);
              return true;
            },
          }
        : null;
    const registration = {
      pushManager: {
        getSubscription: async () => current(),
        subscribe: async (options: { applicationServerKey: Uint8Array }) => {
          // The server's VAPID public key: an uncompressed P-256 point.
          if (options.applicationServerKey.length !== 65) throw new Error('bad applicationServerKey');
          localStorage.setItem(KEY, '1');
          return current();
        },
      },
    };
    Object.defineProperty(navigator, 'serviceWorker', {
      configurable: true,
      value: {
        register: async () => registration,
        getRegistration: async () => registration,
        ready: Promise.resolve(registration),
      },
    });
    Object.defineProperty(window, 'PushManager', {
      configurable: true,
      value: function PushManager() {},
    });
    Object.defineProperty(Notification, 'requestPermission', {
      configurable: true,
      value: async () => 'granted',
    });
  }, subscription);
};

const openNotifications = async (page: Page) => {
  await page.goto('/settings?tab=security');
  await expect(page.getByRole('heading', { name: 'Notifications', exact: true })).toBeVisible();
};

test.describe('Push notifications', () => {
  test.use({ asThrowawayUser: true });

  test('turns notifications on for this browser, recognizes it after a reload, and removes it', async ({ page }) => {
    const subscription = fakeSubscription();
    await fakePushService(page, subscription);
    await openNotifications(page);
    await expect(page.getByText('No device receives notifications yet.')).toBeVisible();

    await page.getByRole('button', { name: 'Turn on notifications' }).click();
    await expect(page.getByText('Notifications are on for this device.')).toBeVisible();
    const devices = page.getByRole('list', { name: 'Notification devices' }).getByRole('listitem');
    await expect(devices).toHaveCount(1);
    await expect(devices.first()).toContainText('This device');
    await expect(page.getByRole('button', { name: 'Turn on notifications' })).toHaveCount(0);

    const stored = await (await page.request.get('/api/push/subscriptions')).json();
    expect(stored).toHaveLength(1);
    expect(stored[0].endpoint).toBe(subscription.endpoint);

    await page.reload();
    await expect(devices.first()).toContainText('This device');
    await expect(page.getByRole('button', { name: 'Turn on notifications' })).toHaveCount(0);

    // What the devices are notified about is saved at once and survives a reload.
    const mail = page.getByRole('checkbox', { name: 'Important mail' });
    await expect(mail).toBeChecked();
    await mail.click();
    await expect(mail).not.toBeChecked();
    await expect(page.getByLabel('Quiet until')).toBeEnabled();
    await page.getByLabel('Quiet until').selectOption('08:00');
    await expect(page.getByLabel('Quiet until')).toBeEnabled();
    await page.getByLabel('At most per day').selectOption('No limit');
    await expect(page.getByLabel('At most per day')).toBeEnabled();
    await page.reload();
    await expect(mail).not.toBeChecked();
    await expect(page.getByLabel('Quiet until')).toHaveValue('8');
    await expect(page.getByLabel('At most per day')).toHaveValue('0');

    await devices
      .first()
      .getByRole('button', { name: /^Remove / })
      .click();
    await expect(page.getByText('No device receives notifications yet.')).toBeVisible();
    await expect(page.getByRole('button', { name: 'Turn on notifications' })).toBeVisible();
    expect(await (await page.request.get('/api/push/subscriptions')).json()).toEqual([]);
  });

  test('refuses a subscription whose endpoint is not a known push service', async ({ page }) => {
    const subscription = {
      ...fakeSubscription(),
      endpoint: 'https://push.example.com/send/abc',
    };
    await fakePushService(page, subscription);
    await openNotifications(page);

    await page.getByRole('button', { name: 'Turn on notifications' }).click();
    await expect(page.getByRole('alert')).toBeVisible();
    expect(await (await page.request.get('/api/push/subscriptions')).json()).toEqual([]);
  });

  test('serves an installable app: manifest, icons and the service worker', async ({ page }) => {
    await page.goto('/login');
    await expect(page.locator('link[rel="manifest"]')).toHaveAttribute('href', '/manifest.webmanifest');

    const manifest = await (await page.request.get('/manifest.webmanifest')).json();
    expect(manifest.display).toBe('standalone');
    expect(manifest.start_url).toBe('/');
    for (const icon of manifest.icons) {
      const response = await page.request.get(icon.src);
      expect(response.status(), icon.src).toBe(200);
      expect(response.headers()['content-type']).toContain('image/png');
    }
    expect((await page.request.get('/icons/apple-touch-icon.png')).status()).toBe(200);

    const worker = await page.request.get('/sw.js');
    expect(worker.status()).toBe(200);
    expect(worker.headers()['content-type']).toContain('javascript');
    expect(await worker.text()).toContain("addEventListener('push'");
    expect(await worker.text()).toContain('/api/push/actions');
  });

  test('a button pressed on a notification needs its own token, not the session', async ({ page }) => {
    await page.goto('/settings?tab=security');
    // The signed-in session's cookie goes along here, without a CSRF header: the route must neither take the
    // session for an answer nor reject the request for the missing header. Only the token counts, and this is none.
    const answer = await page.request.post('/api/push/actions', {
      data: { token: 'not-a-token-of-this-server-0000', action: 'answer-0' },
    });
    expect(answer.status()).toBe(409);
    expect((await answer.json()).detail).toBe('this notification can no longer be answered');
    // Too short to be a token at all.
    expect((await page.request.post('/api/push/actions', { data: { token: 'x', action: 'deny' } })).status()).toBe(422);
  });
});
