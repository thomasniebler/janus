import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

/**
 * Runs the real `public/sw.js` against a stand-in for the worker's global scope, so what a device shows for a push
 * and what a pressed button sends are tested as shipped.
 */
const SOURCE = readFileSync(resolve(__dirname, '../../public/sw.js'), 'utf8');

type Listener = (event: Record<string, unknown>) => void;

const loadWorker = (maxActions: number | undefined) => {
  const listeners: Record<string, Listener> = {};
  const shown: { title: string; options: Record<string, unknown> }[] = [];
  const opened: string[] = [];
  const scope = {
    addEventListener: (name: string, listener: Listener) => {
      listeners[name] = listener;
    },
    skipWaiting: vi.fn(),
    registration: {
      showNotification: (title: string, options: Record<string, unknown>) => {
        shown.push({ title, options });
        return Promise.resolve();
      },
    },
    clients: {
      claim: vi.fn(),
      matchAll: () => Promise.resolve([]),
      openWindow: (path: string) => {
        opened.push(path);
        return Promise.resolve();
      },
    },
    navigator: {},
  };
  const notification = maxActions === undefined ? undefined : { maxActions };
  const fetchMock = vi.fn();
  new Function('self', 'Notification', 'fetch', SOURCE)(scope, notification, fetchMock);
  const dispatch = async (name: string, event: Record<string, unknown>) => {
    const pending: Promise<unknown>[] = [];
    listeners[name]({ ...event, waitUntil: (work: Promise<unknown>) => pending.push(work) });
    await Promise.all(pending);
  };
  return { dispatch, shown, opened, fetchMock };
};

const push = (payload: unknown) => ({ data: { json: () => payload } });

const QUESTION = {
  title: 'Janus has a question',
  body: 'Send the reminder to Anna?',
  url: '/chat?conversation=7',
  tag: 'question:12',
  actions: [
    { action: 'answer-0', title: 'Yes' },
    { action: 'answer-1', title: 'No' },
    { action: 'skip', title: 'Skip' },
  ],
  action_token: 'token-abc',
};

describe('service worker', () => {
  beforeEach(() => vi.clearAllMocks());
  afterEach(() => vi.restoreAllMocks());

  it('shows the answers under a question, as many as the device has room for', async () => {
    const worker = loadWorker(2);
    await worker.dispatch('push', push(QUESTION));

    expect(worker.shown).toHaveLength(1);
    expect(worker.shown[0].options.actions).toEqual([
      { action: 'answer-0', title: 'Yes' },
      { action: 'answer-1', title: 'No' },
    ]);
    expect(worker.shown[0].options.data).toEqual({ url: '/chat?conversation=7', token: 'token-abc' });
  });

  it('keeps Skip where there is room for three buttons', async () => {
    const worker = loadWorker(3);
    await worker.dispatch('push', push(QUESTION));
    expect((worker.shown[0].options.actions as unknown[]).length).toBe(3);
  });

  it.each([undefined, 0])('shows a plain notification on a device without buttons (maxActions %s)', async (maxActions) => {
    const worker = loadWorker(maxActions);
    await worker.dispatch('push', push(QUESTION));

    expect(worker.shown).toHaveLength(1);
    expect(worker.shown[0].options.actions).toBeUndefined();
    expect(worker.shown[0].options.data).toEqual({ url: '/chat?conversation=7' });
  });

  it('shows no buttons without a token, and drops malformed ones', async () => {
    const worker = loadWorker(2);
    await worker.dispatch('push', push({ ...QUESTION, action_token: undefined }));
    await worker.dispatch('push', push({ ...QUESTION, actions: [{ action: '', title: 'x' }, { title: 'y' }, 'z', null] }));
    expect(worker.shown[0].options.actions).toBeUndefined();
    expect(worker.shown[1].options.actions).toBeUndefined();
  });

  it('sends a pressed button with the token and without cookies, and does not open the app', async () => {
    const worker = loadWorker(2);
    worker.fetchMock.mockResolvedValue({ ok: true });
    const close = vi.fn();

    await worker.dispatch('notificationclick', {
      action: 'answer-1',
      notification: { close, data: { url: '/chat?conversation=7', token: 'token-abc' } },
    });

    expect(close).toHaveBeenCalledOnce();
    expect(worker.fetchMock).toHaveBeenCalledWith('/api/push/actions', {
      method: 'POST',
      credentials: 'omit',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ token: 'token-abc', action: 'answer-1' }),
    });
    expect(worker.opened).toEqual([]);
  });

  it('opens the item when the server no longer takes the answer', async () => {
    const worker = loadWorker(2);
    worker.fetchMock.mockResolvedValue({ ok: false });

    await worker.dispatch('notificationclick', {
      action: 'deny',
      notification: { close: vi.fn(), data: { url: '/waiting', token: 'token-abc' } },
    });

    expect(worker.opened).toEqual(['/waiting']);
  });

  it('opens the app on a tap on the notification itself, and only on a path of this origin', async () => {
    const worker = loadWorker(2);
    await worker.dispatch('notificationclick', { action: '', notification: { close: vi.fn(), data: { url: '/day', token: 't' } } });
    await worker.dispatch('notificationclick', { action: '', notification: { close: vi.fn(), data: { url: '//evil.example' } } });

    expect(worker.fetchMock).not.toHaveBeenCalled();
    expect(worker.opened).toEqual(['/day', '/']);
  });
});
