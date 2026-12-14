/**
 * The browser side of Web Push: feature detection, the service worker registration and the
 * `PushManager` subscription. The server side lives behind `pushApi`.
 */

/**
 * - `ready`: this browser can subscribe now.
 * - `needs-install`: an iPhone or iPad browser tab. iOS offers Web Push only to a web app opened
 *   from the Home Screen.
 * - `unsupported`: no Web Push here (an old browser, or a page not served over HTTPS).
 */
export type PushSupport = 'ready' | 'needs-install' | 'unsupported';

/** The parts of a browser `PushSubscription` the server stores. */
export interface BrowserSubscription {
  endpoint: string;
  keys: { p256dh: string; auth: string };
}

/** The user (or the browser's settings) refused notifications for this site. */
export class PushPermissionError extends Error {
  constructor() {
    super('Notifications are blocked for this site.');
    this.name = 'PushPermissionError';
  }
}

/** What the settings card needs from the browser; stories and tests pass a fake. */
export interface PushBrowser {
  support(): PushSupport;
  /** The endpoint of this browser's current subscription, or null without one. */
  currentEndpoint(): Promise<string | null>;
  /**
   * Ask for permission and subscribe. Call it straight from a click handler: Safari grants the
   * permission prompt only inside a user gesture. Rejects with `PushPermissionError` when refused.
   */
  subscribe(publicKey: string): Promise<BrowserSubscription>;
  unsubscribe(): Promise<void>;
  defaultName(): string;
}

const SERVICE_WORKER_URL = '/sw.js';

interface Environment {
  userAgent: string;
  maxTouchPoints: number;
  standalone: boolean;
  hasServiceWorker: boolean;
  hasPushManager: boolean;
  hasNotification: boolean;
  secure: boolean;
}

/** iPadOS reports itself as a Mac; a Mac with a touch screen does not exist. */
const isAppleMobile = (env: Pick<Environment, 'userAgent' | 'maxTouchPoints'>): boolean =>
  /iPad|iPhone|iPod/.test(env.userAgent) || (/Macintosh/.test(env.userAgent) && env.maxTouchPoints > 1);

export const detectSupport = (env: Environment): PushSupport => {
  if (env.secure && env.hasServiceWorker && env.hasPushManager && env.hasNotification) return 'ready';
  if (env.secure && isAppleMobile(env) && !env.standalone) return 'needs-install';
  return 'unsupported';
};

export const deviceName = (env: Pick<Environment, 'userAgent' | 'maxTouchPoints'>): string => {
  const ua = env.userAgent;
  if (/iPhone|iPod/.test(ua)) return 'iPhone';
  if (isAppleMobile(env)) return 'iPad';
  if (/Android/.test(ua)) return 'Android device';
  if (/Macintosh/.test(ua)) return 'Mac';
  if (/Windows/.test(ua)) return 'Windows PC';
  if (/Linux/.test(ua)) return 'Linux PC';
  return 'Browser';
};

/** `applicationServerKey` wants the raw key bytes; the server sends them base64url-encoded. */
export const base64UrlToBytes = (value: string): Uint8Array<ArrayBuffer> => {
  const base64 = value.replace(/-/g, '+').replace(/_/g, '/');
  const binary = atob(base64 + '='.repeat((4 - (base64.length % 4)) % 4));
  const bytes = new Uint8Array(new ArrayBuffer(binary.length));
  for (let index = 0; index < binary.length; index += 1) bytes[index] = binary.charCodeAt(index);
  return bytes;
};

const currentEnvironment = (): Environment => ({
  userAgent: navigator.userAgent,
  maxTouchPoints: navigator.maxTouchPoints ?? 0,
  standalone:
    (navigator as Navigator & { standalone?: boolean }).standalone === true ||
    window.matchMedia?.('(display-mode: standalone)').matches === true,
  hasServiceWorker: 'serviceWorker' in navigator,
  hasPushManager: 'PushManager' in window,
  hasNotification: 'Notification' in window,
  secure: window.isSecureContext,
});

const registration = async (): Promise<ServiceWorkerRegistration> => {
  await navigator.serviceWorker.register(SERVICE_WORKER_URL, { scope: '/' });
  return navigator.serviceWorker.ready;
};

const toBrowserSubscription = (subscription: PushSubscription): BrowserSubscription => {
  const json = subscription.toJSON();
  const p256dh = json.keys?.p256dh;
  const auth = json.keys?.auth;
  if (!json.endpoint || !p256dh || !auth) throw new Error('The browser returned an incomplete push subscription.');
  return { endpoint: json.endpoint, keys: { p256dh, auth } };
};

const subscribeWith = async (manager: PushManager, publicKey: string): Promise<PushSubscription> => {
  const options = {
    userVisibleOnly: true,
    applicationServerKey: base64UrlToBytes(publicKey),
  };
  try {
    return await manager.subscribe(options);
  } catch (error) {
    // A subscription made for another server key (a restored or re-keyed instance) blocks a new one.
    if (!(error instanceof DOMException) || error.name !== 'InvalidStateError') throw error;
    await (await manager.getSubscription())?.unsubscribe();
    return manager.subscribe(options);
  }
};

/** The real browser. */
export const browserPush: PushBrowser = {
  support: () => detectSupport(currentEnvironment()),
  currentEndpoint: async () => {
    const existing = await navigator.serviceWorker.getRegistration('/');
    return (await existing?.pushManager.getSubscription())?.endpoint ?? null;
  },
  subscribe: async (publicKey) => {
    // First, with nothing awaited before it, so the prompt still counts as part of the click.
    const permission = await Notification.requestPermission();
    if (permission !== 'granted') throw new PushPermissionError();
    return toBrowserSubscription(await subscribeWith((await registration()).pushManager, publicKey));
  },
  unsubscribe: async () => {
    const existing = await navigator.serviceWorker.getRegistration('/');
    await (await existing?.pushManager.getSubscription())?.unsubscribe();
  },
  defaultName: () => deviceName(currentEnvironment()),
};
