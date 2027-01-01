import { useQuery } from '@tanstack/react-query';

import { dashboardApi, plannerApi } from '../../../api';
import { DAYS_SHOWN, startOfDay } from './dayPlan';

/** An event that began up to this many days ago can still be going on. */
const DAYS_BACK = 31;

const shiftDays = (day: Date, days: number): Date => {
  const shifted = startOfDay(day);
  shifted.setDate(shifted.getDate() + days);
  return shifted;
};

/** Every event the Day page can show. Without a range the endpoint answers today's events only. */
export const useDayEvents = (now: Date) => {
  const start = shiftDays(now, -DAYS_BACK).toISOString();
  const end = shiftDays(now, DAYS_SHOWN).toISOString();
  return useQuery({
    queryKey: ['planner', 'events', start, end],
    queryFn: async () => (await plannerApi.getEvents({ start, end })).data,
  });
};

export const useDayTasks = () =>
  useQuery({ queryKey: ['planner', 'tasks'], queryFn: async () => (await plannerApi.getTasks()).data });

/** The same queries (and keys) as the dashboard's suggestions card and Important Emails widget. */
export const useDaySuggestions = () =>
  useQuery({ queryKey: ['planner', 'suggestions'], queryFn: async () => (await plannerApi.getSuggestions()).data });

export const useDayMail = () =>
  useQuery({
    queryKey: ['dashboard', 'important-emails'],
    queryFn: async () => (await dashboardApi.getImportantEmails()).data,
    refetchInterval: 30000,
  });

export const useDayWhatsApp = () =>
  useQuery({
    queryKey: ['dashboard', 'whatsapp-messages'],
    queryFn: async () => (await dashboardApi.getWhatsAppMessages()).data,
    refetchInterval: 30000,
  });

/** What a change to a task, event or suggestion makes stale. */
export const PLAN_QUERY_KEYS = [['planner'], ['dashboard', 'schedule'], ['dashboard', 'tasks']] as const;
