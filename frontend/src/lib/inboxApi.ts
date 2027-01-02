import { z } from 'zod';
import api from './httpClient';
import { parseResponse, type Parsed } from './apiValidation';

/** What a token opens: the action inbox, or adding tasks. Never both. */
export type DeviceTokenScope = 'inbox' | 'tasks' | 'mcp';

/** A device token without its secret. */
const deviceTokenSchema = z.looseObject({
  id: z.number(),
  name: z.string(),
  token_prefix: z.string(),
  scope: z.enum(['inbox', 'tasks', 'mcp']).default('inbox'),
  created_at: z.string(),
  last_used_at: z.string().nullable().default(null),
});

/** A freshly created token: `token` is shown once and cannot be read again. */
const deviceTokenCreatedSchema = deviceTokenSchema.extend({ token: z.string() });

export type DeviceToken = z.infer<typeof deviceTokenSchema>;
export type DeviceTokenCreated = z.infer<typeof deviceTokenCreatedSchema>;

/** Device tokens for scripts and devices (web session only). */
export const inboxApi = {
  listTokens: (): Parsed<DeviceToken[]> => parseResponse(z.array(deviceTokenSchema))(api.get('/api/inbox/tokens')),
  createToken: (name: string, scope: DeviceTokenScope): Parsed<DeviceTokenCreated> =>
    parseResponse(deviceTokenCreatedSchema)(api.post('/api/inbox/tokens', { name, scope })),
  revokeToken: (id: number) => api.delete(`/api/inbox/tokens/${id}`),
};
