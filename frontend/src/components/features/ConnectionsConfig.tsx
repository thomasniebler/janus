import React, { useState } from 'react';
import axios from 'axios';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { AlertCircle, CalendarPlus, CheckCircle2, KeyRound, Link2, RefreshCw, Unlink } from 'lucide-react';
import { authApi, connectionsApi } from '../../api';
import { Card, CardContent, CardHeader } from '../ui/Card';
import { Button } from '../ui/Button';
import { Badge } from '../ui/Badge';
import { HelpTip } from '../ui/HelpTip';
import { NewEventsCard } from './planner/NewEventsCard';
import { ProviderCalendars } from './planner/ProviderCalendars';
import { TaskHomeCard } from './planner/TaskHomeCard';
import { AllowDriveButton } from './coaches/AllowDriveButton';
import type { ConnectionProvider, ConnectionsOverview, ConnectionStatus } from '../../types';

/** The backend's `detail` for a failed request, else the request's own error, else `fallback`. */
const requestErrorMessage = (error: unknown, fallback: string) =>
  axios.isAxiosError(error) ? ((error.response?.data as { detail?: string })?.detail ?? error.message) : fallback;

const PROVIDER_COPY: Record<ConnectionProvider, { title: string; blurb: string; uses: string }> = {
  google: {
    title: 'Google',
    blurb: 'Google Calendar, Google Tasks and Gmail.',
    uses: 'Calendars and tasks appear on the Day page. Mailboxes are added under Connections → Mail.',
  },
  microsoft: {
    title: 'Microsoft',
    blurb: 'Outlook calendars, Microsoft To Do and Outlook / Microsoft 365 mail.',
    uses: 'Calendars appear on the Day page. Mailboxes are added under Connections → Mail.',
  },
};

interface ProviderCardProps {
  status: ConnectionStatus;
  signInLinked?: boolean;
  onFeedback: (feedback: { status: 'success' | 'error'; message: string }) => void;
}

const DriveAccess: React.FC<{ isAllowed: boolean }> = ({ isAllowed }) => (
  <p>
    Google Drive:{' '}
    {isAllowed
      ? 'allowed. Janus can search and read your files, and writes only into the sheet of a coach.'
      : 'not allowed. Allow it to use a coach with a Google Sheet, or to ask about your files in chat.'}
  </p>
);

const CalendarWriteAccess: React.FC<{ isAllowed: boolean }> = ({ isAllowed }) => (
  <p>
    Calendar changes:{' '}
    {isAllowed
      ? 'allowed. Janus can create, change and delete events, and asks you before each one unless you switch that off.'
      : 'not allowed. Janus only reads your calendar until you allow it.'}
  </p>
);

/** What the connection may do beyond reading calendars, tasks and mail. */
const OptionalAccess: React.FC<{ status: ConnectionStatus }> = ({ status }) => (
  <>
    {status.calendar_write_supported && <CalendarWriteAccess isAllowed={status.calendar_write_ready} />}
    {status.files_supported && <DriveAccess isAllowed={status.files_ready} />}
  </>
);

/** The buttons for optional access that is still missing. */
const AllowButtons: React.FC<{ status: ConnectionStatus; onSignIn: () => void; isPending: boolean }> = ({
  status,
  onSignIn,
  isPending,
}) => {
  if (!status.configured) return null;
  return (
    <>
      {/* The ordinary sign-in asks for calendar changes too, so allowing them is a reconnect. */}
      {status.calendar_write_supported && !status.calendar_write_ready && (
        <Button onClick={onSignIn} isLoading={isPending} icon={<CalendarPlus size={16} />}>
          Allow calendar changes
        </Button>
      )}
      {status.files_supported && !status.files_ready && <AllowDriveButton />}
    </>
  );
};

const ProviderCard: React.FC<ProviderCardProps> = ({ status, signInLinked, onFeedback }) => {
  const queryClient = useQueryClient();
  const copy = PROVIDER_COPY[status.provider];

  const connectMutation = useMutation({
    mutationFn: async () => (await connectionsApi.getAuthUrl(status.provider)).data.url,
    // Hand the browser to the provider's consent screen; it returns to Settings -> Connections -> Calendar & tasks.
    onSuccess: (url) => {
      window.location.href = url;
    },
    onError: (error) =>
      onFeedback({ status: 'error', message: requestErrorMessage(error, `Could not start the ${copy.title} sign-in.`) }),
  });

  const disconnectMutation = useMutation({
    mutationFn: async () => {
      await connectionsApi.disconnect(status.provider);
      // Sign-In linking is separate from the connection and may already be absent.
      if (status.provider === 'google') await Promise.allSettled([authApi.unlinkGoogle()]);
    },
    onSuccess: () => {
      for (const key of ['connections', 'planner', 'planner-accounts', 'me', 'email-accounts']) {
        queryClient.invalidateQueries({ queryKey: [key] });
      }
      onFeedback({ status: 'success', message: `${copy.title} disconnected.` });
    },
    onError: (error) =>
      onFeedback({ status: 'error', message: requestErrorMessage(error, `Failed to disconnect ${copy.title}.`) }),
  });

  return (
    <Card>
      <CardHeader>
        <div className="flex items-center justify-between gap-3">
          <div className="space-y-1">
            <h3 className="text-lg font-bold">{copy.title}</h3>
            <p className="text-sm text-gray-500 dark:text-gray-400">{copy.blurb}</p>
          </div>
          {status.connected && (
            <Badge variant="success" className="shrink-0">
              Connected
            </Badge>
          )}
        </div>
      </CardHeader>
      <CardContent className="space-y-4">
        {status.connected && (
          <div className="rounded-xl border border-green-200 bg-green-50 p-4 text-sm text-green-800 dark:border-green-900/50 dark:bg-green-900/20 dark:text-green-200 space-y-1">
            <div className="flex items-center gap-2 font-bold">
              <CheckCircle2 size={16} />
              {status.account_email ? `Connected as ${status.account_email}` : `${copy.title} is connected`}
            </div>
            <p>{copy.uses}</p>
            {status.mail_supported && !status.mail_ready && <p>Mail access was not granted. Reconnect to add a mailbox.</p>}
            <OptionalAccess status={status} />
            {status.provider === 'google' && signInLinked !== undefined && (
              <p>Sign in with Google: {signInLinked ? 'linked' : 'not linked'}</p>
            )}
          </div>
        )}

        {!status.configured && (
          <div className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900 dark:border-amber-900/50 dark:bg-amber-900/20 dark:text-amber-200 space-y-2">
            <div className="flex items-center gap-2 font-bold">
              <KeyRound size={16} />
              {copy.title} is not set up on this server
            </div>
            <p>
              Add {status.config_keys.map((key) => (
                <code key={key} className="mx-0.5 rounded bg-white/60 px-1 py-0.5 text-xs dark:bg-black/30">
                  {key}
                </code>
              ))}{' '}
              to <code className="text-xs">~/.config/janus/settings.toml</code> and restart Janus. Register these redirect URIs
              with the provider:
            </p>
            <ul className="space-y-1">
              {status.redirect_uris.map((uri) => (
                <li key={uri}>
                  <code className="rounded bg-white/60 px-1 py-0.5 text-xs dark:bg-black/30">{uri}</code>
                </li>
              ))}
            </ul>
          </div>
        )}

        <div className="flex flex-wrap items-center gap-3">
          {status.connected ? (
            <>
              <Button
                variant="secondary"
                onClick={() => connectMutation.mutate()}
                isLoading={connectMutation.isPending}
                disabled={!status.configured}
                icon={<RefreshCw size={16} />}
              >
                Reconnect
              </Button>
              <AllowButtons
                status={status}
                onSignIn={() => connectMutation.mutate()}
                isPending={connectMutation.isPending}
              />
              <Button
                variant="danger"
                onClick={() => disconnectMutation.mutate()}
                isLoading={disconnectMutation.isPending}
                icon={<Unlink size={16} />}
              >
                Disconnect {copy.title}
              </Button>
            </>
          ) : (
            <Button
              onClick={() => connectMutation.mutate()}
              isLoading={connectMutation.isPending}
              disabled={!status.configured}
              icon={<Link2 size={16} />}
            >
              Connect {copy.title}
            </Button>
          )}
        </div>
      </CardContent>
    </Card>
  );
};

/** A provider this server has no client for stays hidden, unless an old connection is still there to remove. */
const isOffered = (status: ConnectionStatus) => status.configured || status.connected;

/** For the operator: how a hidden provider is switched on. */
const MissingProviders: React.FC<{ missing: ConnectionStatus[]; polar: ConnectionsOverview['polar'] }> = ({ missing, polar }) => (
  <>
    {missing.map((status) => (
      <p key={status.provider}>
        To offer {PROVIDER_COPY[status.provider].title}, set <code>{status.config_keys.join(', ')}</code> in settings.toml
        and register <code className="break-all">{status.redirect_uris.join(', ')}</code>.
      </p>
    ))}
    {!polar.configured && (
      <p>
        To let a coach read a Polar watch, create a client at{' '}
        <a href="https://admin.polaraccesslink.com" target="_blank" rel="noreferrer">
          admin.polaraccesslink.com
        </a>{' '}
        with <code className="break-all">{polar.redirect_uri}</code> and set <code>{polar.config_keys.join(', ')}</code>.
      </p>
    )}
  </>
);

/** Settings -> Connections -> Calendar & tasks: one "Connect" button per provider and, once connected, its calendars. */
export const ConnectionsConfig: React.FC = () => {
  const [feedback, setFeedback] = useState<{ status: 'success' | 'error'; message: string } | null>(null);

  const { data: overview, isLoading } = useQuery({
    queryKey: ['connections'],
    queryFn: async () => (await connectionsApi.getOverview()).data,
  });
  const { data: currentUser } = useQuery({
    queryKey: ['me'],
    queryFn: async () => (await authApi.getMe()).data,
  });

  if (isLoading || !overview) {
    return (
      <Card>
        <CardContent className="h-32 flex items-center justify-center">
          <RefreshCw className="animate-spin text-primary" />
        </CardContent>
      </Card>
    );
  }

  const statuses = [overview.google, overview.microsoft];
  const missing = statuses.filter((status) => !status.configured);
  const offered = statuses.filter(isOffered).map((status) => PROVIDER_COPY[status.provider].title);

  return (
    <div className="space-y-4 md:space-y-6">
      <div className="flex items-center gap-1">
        <h2 className="text-xl font-bold">Accounts</h2>
        <HelpTip label="Accounts">
          {offered.length > 0 && (
            <p>
              Connect {offered.join(' or ')} once. Then pick the calendars here and add mailboxes under Settings →
              Connections → Mail.
            </p>
          )}
          <MissingProviders missing={missing} polar={overview.polar} />
        </HelpTip>
      </div>
      {offered.length === 0 && (
        <p className="text-sm text-gray-500 dark:text-gray-400">No account can be connected on this server yet.</p>
      )}
      {isOffered(overview.google) && (
        <ProviderCard status={overview.google} signInLinked={currentUser?.google_linked ?? false} onFeedback={setFeedback} />
      )}
      {overview.google.connected && <ProviderCalendars provider="google" />}
      {overview.google.connected && <NewEventsCard />}
      {isOffered(overview.microsoft) && <ProviderCard status={overview.microsoft} onFeedback={setFeedback} />}
      {overview.microsoft.connected && <ProviderCalendars provider="microsoft" />}
      <TaskHomeCard />
      {feedback && (
        <div
          role="status"
          className={`p-4 rounded-2xl text-sm flex items-center gap-3 ${
            feedback.status === 'success'
              ? 'bg-green-50 text-green-600 dark:bg-green-900/20 dark:text-green-400'
              : 'bg-red-50 text-red-600 dark:bg-red-900/20 dark:text-red-400'
          }`}
        >
          {feedback.status === 'success' ? <CheckCircle2 size={16} /> : <AlertCircle size={16} />}
          {feedback.message}
        </div>
      )}
    </div>
  );
};
