import type { VacationPeriod, VacationStatus } from '../lib/vacationApi';

export const vacationPeriod: VacationPeriod = {
  id: 1,
  phase: 'active',
  title: null,
  start_date: '2026-08-03',
  end_date: '2026-08-14',
  timezone: 'Europe/Berlin',
  starts_at: '2026-08-02T22:00:00Z',
  ends_at: '2026-08-14T22:00:00Z',
};

/** No vacation planned, alerts and Teams set up. */
export const vacationOff: VacationStatus = {
  current: null,
  proposals: [],
  held: null,
  vip_senders: '',
  alerts_ready: true,
  alerts_problem: null,
  teams_available: true,
  unreadable: [],
};

export const vacationActive: VacationStatus = {
  ...vacationOff,
  current: vacationPeriod,
  held: { mail: 12, teams: 1, calendar: 0, janus: 2 },
};

export const vacationProposed: VacationStatus = {
  ...vacationOff,
  proposals: [{ ...vacationPeriod, id: 2, phase: 'proposed', title: 'Urlaub Kroatien' }],
};
