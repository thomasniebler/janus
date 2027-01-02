import { z } from 'zod';
import api from './httpClient';
import { parseResponse } from './apiValidation';

const statusSchema = z.looseObject({ enabled: z.boolean(), recovery_codes_left: z.number().catch(0) });
const enrolmentSchema = z.looseObject({ secret: z.string(), uri: z.string(), qr: z.string().nullable().optional() });
const recoverySchema = z.looseObject({ recovery_codes: z.array(z.string()) });

export type LoginCodeStatus = z.infer<typeof statusSchema>;
export type LoginCodeEnrolment = z.infer<typeof enrolmentSchema>;

export const loginCodeKey = ['login-code'] as const;

/** What the sign-in route answers when the password was right and only the code is missing. */
export const LOGIN_CODE_REQUIRED = 'login_code_required';

export const loginCodeApi = {
  status: async () => (await parseResponse(statusSchema)(api.get('/api/auth/login-code'))).data,
  start: async (password: string) =>
    (await parseResponse(enrolmentSchema)(api.post('/api/auth/login-code/start', { password }))).data,
  confirm: async (code: string) =>
    (await parseResponse(recoverySchema)(api.post('/api/auth/login-code/confirm', { code }))).data.recovery_codes,
  off: async (password: string, code: string) =>
    (await parseResponse(statusSchema)(api.post('/api/auth/login-code/off', { password, code }))).data,
};
