import { z } from 'zod';
import api from './httpClient';
import { parseResponse, type Parsed } from './apiValidation';

const pushConfigSchema = z.looseObject({ public_key: z.string() });

/** A browser registered for notifications. `endpoint` lets a browser recognize its own entry. */
const pushSubscriptionSchema = z.looseObject({
  id: z.number(),
  name: z.string(),
  endpoint: z.string(),
  created_at: z.string(),
  last_success_at: z.string().nullable().default(null),
  last_error: z.string().nullable().default(null),
});

const pushTestResultSchema = z.looseObject({
  ok: z.boolean(),
  error: z.string().nullable().default(null),
});

const pushPreferencesSchema = z.looseObject({
  replies: z.boolean(),
  questions: z.boolean(),
  tasks: z.boolean(),
  mail: z.boolean(),
  remind: z.boolean(),
  quiet_start_hour: z.number(),
  quiet_end_hour: z.number(),
  daily_limit: z.number().default(30),
  timezone: z.string(),
});

/** What the devices are notified about besides the action inbox; `timezone` is the clock of the quiet hours. */
export type PushPreferences = z.infer<typeof pushPreferencesSchema>;
export type PushSubscriptionInfo = z.infer<typeof pushSubscriptionSchema>;
export type PushTestResult = z.infer<typeof pushTestResultSchema>;

/** What a browser hands over after subscribing: `PushSubscription.toJSON()` plus a device name. */
export interface PushSubscriptionRequest {
  name: string;
  endpoint: string;
  keys: { p256dh: string; auth: string };
}

/** Web Push: the browsers and Home Screen web apps that get notifications, and what about. */
export const pushApi = {
  config: (): Parsed<z.infer<typeof pushConfigSchema>> => parseResponse(pushConfigSchema)(api.get('/api/push/config')),
  list: (): Parsed<PushSubscriptionInfo[]> =>
    parseResponse(z.array(pushSubscriptionSchema))(api.get('/api/push/subscriptions')),
  subscribe: (body: PushSubscriptionRequest): Parsed<PushSubscriptionInfo> =>
    parseResponse(pushSubscriptionSchema)(api.post('/api/push/subscriptions', body)),
  remove: (id: number) => api.delete(`/api/push/subscriptions/${id}`),
  preferences: (): Parsed<PushPreferences> =>
    parseResponse(pushPreferencesSchema)(
      api.get('/api/push/preferences', { params: { timezone: Intl.DateTimeFormat().resolvedOptions().timeZone } }),
    ),
  updatePreferences: (body: PushPreferences): Parsed<PushPreferences> =>
    parseResponse(pushPreferencesSchema)(api.put('/api/push/preferences', body)),
  test: (id: number): Parsed<PushTestResult> =>
    parseResponse(pushTestResultSchema)(api.post(`/api/push/subscriptions/${id}/test`)),
};
