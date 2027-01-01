import React, { useState } from 'react';
import axios from 'axios';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { AlertCircle, BellRing, Check, RefreshCw, Send, Trash2 } from 'lucide-react';
import { pushApi, type PushSubscriptionInfo } from '../../lib/pushApi';
import {
  browserPush,
  PushPermissionError,
  type BrowserSubscription,
  type PushBrowser,
  type PushSupport,
} from '../../lib/webPush';
import { PushPreferencesForm } from './PushPreferencesForm';
import { Button } from '../ui/Button';
import { Card, CardContent, CardHeader } from '../ui/Card';
import { HelpTip } from '../ui/HelpTip';

const subscriptionsQueryKey = ['push', 'subscriptions'] as const;
const configQueryKey = ['push', 'config'] as const;
const endpointQueryKey = ['push', 'endpoint'] as const;

const errorMessage = (error: unknown): string => {
  if (error instanceof PushPermissionError) {
    return 'Notifications are blocked for Janus on this device. Allow them in the system or browser settings, then try again.';
  }
  if (axios.isAxiosError(error)) {
    const detail = error.response?.data?.detail;
    return typeof detail === 'string' ? detail : error.message;
  }
  return error instanceof Error && error.message ? error.message : 'Something went wrong.';
};

/** The API sends an explicit UTC offset, so the value parses to the right instant in any zone. */
const formatWhen = (value: string | null): string => (value ? new Date(value).toLocaleString() : 'never');

const header = (
  <CardHeader>
    <div className="space-y-2">
      <div className="flex items-center gap-1">
        <h2 className="text-xl font-bold flex items-center gap-2">
          <BellRing size={24} className="text-primary" />
          Notifications
        </h2>
        <HelpTip label="Notifications">
          Tells this device when something waits for you. The message shows its title and is encrypted on its way.
        </HelpTip>
      </div>
    </div>
  </CardHeader>
);

const Notice: React.FC<{
  tone: 'error' | 'success';
  children: React.ReactNode;
}> = ({ tone, children }) => (
  <div
    role={tone === 'error' ? 'alert' : 'status'}
    className={`p-4 rounded-2xl text-sm flex items-center gap-3 ${
      tone === 'error'
        ? 'bg-red-50 text-red-600 dark:bg-red-900/20 dark:text-red-400'
        : 'bg-green-50 text-green-700 dark:bg-green-900/20 dark:text-green-300'
    }`}
  >
    {tone === 'error' ? <AlertCircle size={20} /> : <Check size={20} />}
    <p className="font-medium">{children}</p>
  </div>
);

const SubscriptionRow: React.FC<{
  subscription: PushSubscriptionInfo;
  isThisDevice: boolean;
  busy: boolean;
  onTest: () => void;
  onRemove: () => void;
}> = ({ subscription, isThisDevice, busy, onTest, onRemove }) => (
  <li className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-gray-200 p-3 dark:border-gray-700">
    <div className="min-w-0">
      <p className="font-bold truncate">
        {subscription.name}
        {isThisDevice && <span className="ml-2 text-xs font-medium text-primary">This device</span>}
      </p>
      <p className="text-xs text-gray-500 dark:text-gray-400">
        added {formatWhen(subscription.created_at)} · last delivered {formatWhen(subscription.last_success_at)}
        {subscription.last_error && <> · last error: {subscription.last_error}</>}
      </p>
    </div>
    <div className="flex gap-2">
      <Button variant="ghost" onClick={onTest} disabled={busy} aria-label={`Send test to ${subscription.name}`}>
        <Send size={16} /> Send test
      </Button>
      <Button variant="ghost" onClick={onRemove} disabled={busy} aria-label={`Remove ${subscription.name}`}>
        <Trash2 size={16} /> Remove
      </Button>
    </div>
  </li>
);

const InstallSteps: React.FC = () => (
  <div className="space-y-2 text-sm">
    <p className="font-bold">Add Janus to your Home Screen first</p>
    <p className="text-gray-500 dark:text-gray-400">
      On iPhone and iPad, notifications work only for a web app opened from the Home Screen (iOS 16.4 or later).
    </p>
    <ol className="list-decimal space-y-1 pl-5">
      <li>Open this page in Safari and tap the Share button.</li>
      <li>
        Choose <strong>Add to Home Screen</strong>, then <strong>Add</strong>.
      </li>
      <li>Open Janus from the Home Screen, sign in, and come back to Settings → Security.</li>
    </ol>
  </div>
);

interface Props {
  /** The browser's push APIs; stories and tests pass a fake. */
  browser?: PushBrowser;
}

type Feedback = { tone: 'error' | 'success'; text: string } | null;

/** The card's server and browser state: the device list, this browser's endpoint, and the three actions. */
const usePushDevices = (browser: PushBrowser, ready: boolean) => {
  const queryClient = useQueryClient();
  const [feedback, setFeedback] = useState<Feedback>(null);

  const list = useQuery({
    queryKey: subscriptionsQueryKey,
    queryFn: async () => (await pushApi.list()).data,
  });
  // Loaded ahead of the click: Safari shows the permission prompt only if nothing is awaited before it.
  const { data: config } = useQuery({
    queryKey: configQueryKey,
    queryFn: async () => (await pushApi.config()).data,
    enabled: ready,
    staleTime: Infinity,
  });
  const { data: endpoint } = useQuery({
    queryKey: endpointQueryKey,
    queryFn: () => browser.currentEndpoint(),
    enabled: ready,
  });

  const refresh = () => {
    void queryClient.invalidateQueries({ queryKey: subscriptionsQueryKey });
    void queryClient.invalidateQueries({ queryKey: endpointQueryKey });
  };
  const fail = (error: unknown) => setFeedback({ tone: 'error', text: errorMessage(error) });

  const enable = useMutation({
    mutationFn: async (pending: Promise<BrowserSubscription>) =>
      (
        await pushApi.subscribe({
          name: browser.defaultName(),
          ...(await pending),
        })
      ).data,
    onSuccess: () => {
      setFeedback({
        tone: 'success',
        text: 'Notifications are on for this device.',
      });
      refresh();
    },
    onError: fail,
  });

  const remove = useMutation({
    mutationFn: async (subscription: PushSubscriptionInfo) => {
      await pushApi.remove(subscription.id);
      if (subscription.endpoint === endpoint) await browser.unsubscribe();
    },
    onSuccess: () => {
      setFeedback(null);
      refresh();
    },
    onError: fail,
  });

  const test = useMutation({
    mutationFn: async (subscription: PushSubscriptionInfo) => (await pushApi.test(subscription.id)).data,
    onSuccess: (result) => {
      setFeedback(
        result.ok
          ? { tone: 'success', text: 'Test notification sent.' }
          : {
              tone: 'error',
              text: `The test notification failed: ${result.error ?? 'unknown error'}`,
            },
      );
      refresh();
    },
    onError: fail,
  });

  return {
    list,
    config,
    endpoint: ready ? (endpoint ?? null) : null,
    enable,
    remove,
    test,
    feedback,
  };
};

const SupportNotice: React.FC<{ support: PushSupport }> = ({ support }) => {
  if (support === 'needs-install') return <InstallSteps />;
  if (support === 'unsupported') {
    return (
      <p className="text-sm text-gray-500 dark:text-gray-400">
        This browser cannot receive notifications. They need a current browser and a Janus address that starts with
        https://.
      </p>
    );
  }
  return null;
};

/** Settings card: turn inbox notifications on for this browser, test them, and remove devices. */
export const PushNotificationsSettings: React.FC<Props> = ({ browser = browserPush }) => {
  const support = browser.support();
  const ready = support === 'ready';
  const { list, config, endpoint, enable, remove, test, feedback } = usePushDevices(browser, ready);
  const subscriptions = list.data;

  if (list.isError) {
    return (
      <Card>
        {header}
        <CardContent>
          <Notice tone="error">Could not load your notification devices.</Notice>
        </CardContent>
      </Card>
    );
  }

  if (list.isLoading || !subscriptions) {
    return (
      <Card>
        {header}
        <CardContent className="h-32 flex items-center justify-center">
          <RefreshCw className="animate-spin text-primary" />
        </CardContent>
      </Card>
    );
  }

  const busy = enable.isPending || remove.isPending || test.isPending;
  const thisDeviceIsOn = endpoint !== null && subscriptions.some((item) => item.endpoint === endpoint);

  return (
    <Card>
      {header}
      <CardContent className="space-y-4 md:space-y-6">
        <SupportNotice support={support} />

        {subscriptions.length === 0 ? (
          <p className="text-sm text-gray-500 dark:text-gray-400">No device receives notifications yet.</p>
        ) : (
          <ul aria-label="Notification devices" className="space-y-2">
            {subscriptions.map((subscription) => (
              <SubscriptionRow
                key={subscription.id}
                subscription={subscription}
                isThisDevice={subscription.endpoint === endpoint}
                busy={busy}
                onTest={() => test.mutate(subscription)}
                onRemove={() => remove.mutate(subscription)}
              />
            ))}
          </ul>
        )}

        {ready && !thisDeviceIsOn && (
          <Button
            isLoading={enable.isPending}
            disabled={!config || busy}
            onClick={() => {
              // Started inside the click itself, so the browser's permission prompt is allowed.
              if (config) enable.mutate(browser.subscribe(config.public_key));
            }}
          >
            Turn on notifications
          </Button>
        )}

        {feedback && <Notice tone={feedback.tone}>{feedback.text}</Notice>}

        {subscriptions.length > 0 && <PushPreferencesForm />}
      </CardContent>
    </Card>
  );
};
