import { z } from 'zod';
import api from './httpClient';
import { parseResponse, type Parsed } from './apiValidation';

const vacationPeriodSchema = z.looseObject({
  id: z.number(),
  phase: z.enum(['proposed', 'planned', 'active', 'preparing_digest']),
  title: z.string().nullable().default(null),
  start_date: z.string(),
  end_date: z.string(),
  timezone: z.string(),
  starts_at: z.string(),
  ends_at: z.string(),
});

const vacationStatusSchema = z.looseObject({
  current: vacationPeriodSchema.nullable().default(null),
  proposals: z.array(vacationPeriodSchema),
  held: z
    .looseObject({ mail: z.number(), teams: z.number(), calendar: z.number(), janus: z.number() })
    .nullable()
    .default(null),
  vip_senders: z.string(),
  alerts_ready: z.boolean(),
  alerts_problem: z.enum(['whatsapp', 'worker', 'disabled']).nullable().default(null),
  teams_available: z.boolean(),
  unreadable: z.array(z.enum(['teams', 'calendar'])),
});

export type VacationPeriod = z.infer<typeof vacationPeriodSchema>;
export type VacationStatus = z.infer<typeof vacationStatusSchema>;

/** First and last day away as `YYYY-MM-DD`, both included. */
export interface VacationDates {
  start_date: string;
  end_date: string;
}

const parseStatus = parseResponse(vacationStatusSchema);

/** Vacation mode. Every change answers with the new status. */
export const vacationApi = {
  get: (): Parsed<VacationStatus> => parseStatus(api.get('/api/vacation')),
  plan: (body: VacationDates & { timezone: string }): Parsed<VacationStatus> =>
    parseStatus(api.post('/api/vacation/periods', body)),
  reschedule: (id: number, body: VacationDates): Parsed<VacationStatus> =>
    parseStatus(api.patch(`/api/vacation/periods/${id}`, body)),
  confirm: (id: number): Parsed<VacationStatus> => parseStatus(api.post(`/api/vacation/periods/${id}/confirm`)),
  dismiss: (id: number): Parsed<VacationStatus> => parseStatus(api.post(`/api/vacation/periods/${id}/dismiss`)),
  end: (id: number): Parsed<VacationStatus> => parseStatus(api.post(`/api/vacation/periods/${id}/end`)),
  saveVipSenders: (vip_senders: string): Parsed<VacationStatus> =>
    parseStatus(api.put('/api/vacation/settings', { vip_senders })),
};
