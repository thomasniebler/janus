import React, { useState } from 'react';
import axios from 'axios';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { AlertCircle, Check, Copy, KeyRound, RefreshCw, Trash2 } from 'lucide-react';
import { inboxApi, type DeviceToken, type DeviceTokenCreated, type DeviceTokenScope } from '../../lib/inboxApi';
import { Button } from '../ui/Button';
import { Card, CardContent, CardHeader } from '../ui/Card';
import { Input } from '../ui/Input';
import { HelpTip } from '../ui/HelpTip';

const tokensQueryKey = ['inbox', 'tokens'] as const;

const SCOPES: Record<DeviceTokenScope, { label: string; hint: string }> = {
  inbox: {
    label: 'Read the action inbox',
    hint: 'Reads what waits for you, and can dismiss it or mark it read. For a desktop popup or a script.',
  },
  tasks: {
    label: 'Add tasks',
    hint: 'Adds tasks to your planner and reads nothing. For an iPhone Shortcut.',
  },
  mcp: {
    label: 'Read as an MCP client',
    hint: 'Lets another assistant read your tasks and what Janus remembers, and search your stored mail, tasks and topics. It changes nothing. The address for the client is /api/mcp on this server.',
  },
};

const errorMessage = (error: unknown): string => {
  if (axios.isAxiosError(error)) {
    const detail = error.response?.data?.detail;
    return typeof detail === 'string' ? detail : error.message;
  }
  return 'Something went wrong.';
};

/** The API sends an explicit UTC offset, so the value parses to the right instant in any zone. */
const formatWhen = (value: string | null): string => (value ? new Date(value).toLocaleString() : 'never');

const deviceAccessHeader = (
  <CardHeader>
    <div className="space-y-2">
      <div className="flex items-center gap-1">
        <h2 className="text-xl font-bold flex items-center gap-2">
          <KeyRound size={24} className="text-primary" />
          Desktop and device access
        </h2>
        <HelpTip label="Desktop and device access">
          A token lets one script or device do one thing: read your action inbox, add tasks, or read along as an MCP client. Use one per device, so you can revoke a lost one.
        </HelpTip>
      </div>
    </div>
  </CardHeader>
);

const TokenRow: React.FC<{ token: DeviceToken; onRevoke: (id: number) => void; busy: boolean }> = ({
  token,
  onRevoke,
  busy,
}) => (
  <li className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-gray-200 p-3 dark:border-gray-700">
    <div className="min-w-0">
      <p className="font-bold truncate">{token.name}</p>
      <p className="text-xs text-gray-500 dark:text-gray-400">
        {SCOPES[token.scope].label} · <code>{token.token_prefix}…</code> · created {formatWhen(token.created_at)} · last used{' '}
        {formatWhen(token.last_used_at)}
      </p>
    </div>
    <Button variant="ghost" onClick={() => onRevoke(token.id)} disabled={busy} aria-label={`Revoke ${token.name}`}>
      <Trash2 size={16} /> Revoke
    </Button>
  </li>
);

const ScopeSelect: React.FC<{ value: DeviceTokenScope; onChange: (scope: DeviceTokenScope) => void }> = ({
  value,
  onChange,
}) => {
  const id = React.useId();
  return (
    <div className="min-w-[14rem] flex-1 space-y-1.5">
      <label
        htmlFor={id}
        className="ml-1 text-xs font-bold uppercase tracking-wider text-gray-400 dark:text-gray-500"
      >
        What it may do
      </label>
      <select
        id={id}
        value={value}
        onChange={(event) => onChange(event.target.value as DeviceTokenScope)}
        className="block w-full rounded-xl border border-gray-200 bg-gray-50 px-4 py-2.5 text-sm outline-none focus:border-primary focus:ring-2 focus:ring-primary/20 dark:border-gray-700 dark:bg-dark-bg"
      >
        {Object.entries(SCOPES).map(([scope, { label }]) => (
          <option key={scope} value={scope}>
            {label}
          </option>
        ))}
      </select>
    </div>
  );
};

export const DeviceAccessSettings: React.FC = () => {
  const queryClient = useQueryClient();
  const [name, setName] = useState('');
  const [scope, setScope] = useState<DeviceTokenScope>('inbox');
  const [created, setCreated] = useState<DeviceTokenCreated | null>(null);
  const [feedback, setFeedback] = useState<string | null>(null);

  const {
    data: tokens,
    isLoading,
    isError,
  } = useQuery({
    queryKey: tokensQueryKey,
    queryFn: async () => (await inboxApi.listTokens()).data,
  });

  const createMutation = useMutation({
    mutationFn: async () => (await inboxApi.createToken(name.trim(), scope)).data,
    onSuccess: (token) => {
      setCreated(token);
      setName('');
      setFeedback(null);
      void queryClient.invalidateQueries({ queryKey: tokensQueryKey });
    },
    onError: (error) => setFeedback(errorMessage(error)),
  });

  const revokeMutation = useMutation({
    mutationFn: async (id: number) => inboxApi.revokeToken(id),
    onSuccess: (_response, id) => {
      // Keep a just-created token's one-time secret on screen unless that very token was revoked.
      setCreated((current) => (current?.id === id ? null : current));
      setFeedback(null);
      void queryClient.invalidateQueries({ queryKey: tokensQueryKey });
    },
    onError: (error) => setFeedback(errorMessage(error)),
  });

  if (isError) {
    return (
      <Card>
        {deviceAccessHeader}
        <CardContent>
          <div
            role="alert"
            className="p-4 rounded-2xl text-sm flex items-center gap-3 bg-red-50 text-red-600 dark:bg-red-900/20 dark:text-red-400"
          >
            <AlertCircle size={20} />
            <p className="font-medium">Could not load your device tokens.</p>
          </div>
        </CardContent>
      </Card>
    );
  }

  if (isLoading || !tokens) {
    return (
      <Card>
        {deviceAccessHeader}
        <CardContent className="h-32 flex items-center justify-center">
          <RefreshCw className="animate-spin text-primary" />
        </CardContent>
      </Card>
    );
  }

  return (
    <Card>
      {deviceAccessHeader}
      <CardContent className="space-y-4 md:space-y-6">
        {created && (
          <div
            role="status"
            className="rounded-2xl border border-green-300 bg-green-50 p-4 text-sm dark:border-green-700 dark:bg-green-900/20"
          >
            <p className="flex items-center gap-2 font-bold text-green-700 dark:text-green-300">
              <Check size={16} /> Token created for {created.name}. Copy it now: it is shown only once.
            </p>
            <div className="mt-3 flex gap-2">
              <Input
                aria-label="New device token"
                readOnly
                value={created.token}
                onFocus={(event) => event.target.select()}
              />
              <Button
                variant="ghost"
                onClick={() => void navigator.clipboard?.writeText(created.token)}
                aria-label="Copy token"
              >
                <Copy size={16} /> Copy
              </Button>
            </div>
          </div>
        )}

        {tokens.length === 0 ? (
          <p className="text-sm text-gray-500 dark:text-gray-400">No device tokens yet.</p>
        ) : (
          <ul aria-label="Device tokens" className="space-y-2">
            {tokens.map((token) => (
              <TokenRow
                key={token.id}
                token={token}
                onRevoke={(id) => revokeMutation.mutate(id)}
                busy={revokeMutation.isPending}
              />
            ))}
          </ul>
        )}

        <form
          className="space-y-3"
          onSubmit={(event) => {
            event.preventDefault();
            if (name.trim()) createMutation.mutate();
          }}
        >
          <div className="flex flex-wrap items-end gap-3">
            <div className="min-w-[14rem] flex-1">
              <Input
                label="Device name"
                aria-label="Device name"
                placeholder="Laptop eww popup"
                maxLength={80}
                value={name}
                onChange={(event) => setName(event.target.value)}
              />
            </div>
            <ScopeSelect value={scope} onChange={setScope} />
            <Button type="submit" isLoading={createMutation.isPending} disabled={!name.trim()}>
              Create token
            </Button>
          </div>
          <p className="ml-1 text-xs text-gray-500 dark:text-gray-400">{SCOPES[scope].hint}</p>
        </form>

        {feedback && (
          <div
            role="alert"
            className="p-4 rounded-2xl text-sm flex items-center gap-3 bg-red-50 text-red-600 dark:bg-red-900/20 dark:text-red-400"
          >
            <AlertCircle size={20} />
            <p className="font-medium">{feedback}</p>
          </div>
        )}
      </CardContent>
    </Card>
  );
};
