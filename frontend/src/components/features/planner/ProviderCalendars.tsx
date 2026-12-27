import React from 'react';
import { useQuery } from '@tanstack/react-query';

import { connectionsApi, plannerApi } from '../../../api';
import type { ConnectionProvider } from '../../../types';
import { CalendarSourceCard } from './CalendarSourceCard';

const PROVIDER_CALENDARS: Record<ConnectionProvider, { title: string; queryKey: string; sources: readonly string[] }> = {
  google: { title: 'Google Calendar', queryKey: 'google-calendars', sources: ['google_calendar', 'google_tasks'] },
  microsoft: { title: 'Outlook Calendar', queryKey: 'outlook-calendars', sources: ['microsoft_calendar'] },
};

/** The calendars of a connected provider: which ones sync, when they last did, and the last error. */
export const ProviderCalendars: React.FC<{ provider: ConnectionProvider }> = ({ provider }) => {
  const { title, queryKey, sources } = PROVIDER_CALENDARS[provider];
  const { data: accounts } = useQuery({
    queryKey: ['planner-accounts'],
    queryFn: async () => (await plannerApi.getAccounts()).data,
  });
  return (
    <CalendarSourceCard
      title={title}
      queryKey={queryKey}
      loadCalendars={async () => (await connectionsApi.getCalendars(provider)).data}
      saveCalendars={async (ids) => (await connectionsApi.updateCalendars(provider, ids)).data}
      accounts={(accounts ?? []).filter((account) => sources.includes(account.provider))}
    />
  );
};
