import React, { useState } from 'react';
import { Bot, KeyRound, Plus, RefreshCw, Trash2 } from 'lucide-react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { a2aApi } from '../../a2aApi';
import { a2aPeersApi } from '../../a2aPeersApi';
import type { A2AAgent, AnswerTier } from '../../types';
import { Button } from '../ui/Button';
import { Card, CardContent, CardHeader } from '../ui/Card';
import { Input } from '../ui/Input';
import { HelpTip } from '../ui/HelpTip';
import { formatServerDateTime } from '../../lib/serverTime';
import { TierSelect, ToolPicker } from './A2ASharing';

type Credential = { credential: 'token' | 'pairing'; secret: string };

const EMPTY_FORM = { name: '', base_url: '', credential: 'token', secret: '' } as { name: string; base_url: string } & Credential;

/** The request field a credential is sent in; an empty one is left out. */
const credentialPayload = ({ credential, secret }: Credential) =>
  credential === 'pairing' ? { pairing_secret: secret.trim() || undefined } : { token: secret.trim() || undefined };

const errorMessage = (error: unknown): string => {
  if (error && typeof error === 'object' && 'response' in error) {
    const detail = (error as { response?: { data?: { detail?: unknown } } }).response?.data?.detail;
    if (typeof detail === 'string') return detail;
  }
  return 'The remote agent operation could not be completed.';
};

/** A bearer token, or a pairing secret from another Janus. `group` keeps the radios of several open forms apart. */
const CredentialFields: React.FC<{ group: string; value: Credential; tokenOptional?: boolean; onChange: (value: Credential) => void }> = ({ group, value, tokenOptional = false, onChange }) => {
  const pairing = value.credential === 'pairing';
  return (
    <>
      <fieldset className="space-y-2">
        <legend className="ml-1 text-xs font-bold uppercase tracking-wider text-gray-400 dark:text-gray-500">Credential</legend>
        <div className="flex flex-wrap gap-4 text-sm">
          <label className="flex items-center gap-2"><input type="radio" name={group} checked={!pairing} onChange={() => onChange({ ...value, credential: 'token' })} /> Bearer token</label>
          <label className="flex items-center gap-2"><input type="radio" name={group} checked={pairing} onChange={() => onChange({ ...value, credential: 'pairing' })} /> Pairing secret from another Janus</label>
        </div>
      </fieldset>
      <Input
        help={pairing ? 'Janus tests the secret now, trades it for short-lived tokens and renews them by itself.' : undefined}
        label={pairing ? 'Pairing secret' : `Bearer token${tokenOptional ? ' (optional)' : ''}`}
        type="password"
        autoComplete="off"
        required={pairing || !tokenOptional}
        placeholder={pairing ? 'jpair_…' : undefined}
        value={value.secret}
        onChange={(event) => onChange({ ...value, secret: event.target.value })}
      />
    </>
  );
};

/** Replaces an agent's credential, for example after the other Janus issued a new pairing secret. */
const NewCredentialForm: React.FC<{ agent: A2AAgent; onSaved: () => void; onCancel: () => void }> = ({ agent, onSaved, onCancel }) => {
  const [value, setValue] = useState<Credential>({ credential: agent.token_configured ? 'token' : 'pairing', secret: '' });
  const save = useMutation({ mutationFn: () => a2aApi.update(agent.id, credentialPayload(value)), onSuccess: onSaved });
  return (
    <form className="space-y-3" onSubmit={(event) => { event.preventDefault(); save.mutate(); }}>
      <CredentialFields group={`a2a-credential-${agent.id}`} value={value} onChange={setValue} />
      <div className="flex gap-2">
        <Button type="submit" size="sm" isLoading={save.isPending} disabled={!value.secret.trim()}>Save credential</Button>
        <Button type="button" size="sm" variant="ghost" onClick={onCancel}>Cancel</Button>
      </div>
      {save.isError && <p className="text-sm text-red-400">{errorMessage(save.error)}</p>}
    </form>
  );
};

/** Whether the connection works, and since when it does not. */
const ConnectionStatus: React.FC<{ agent: A2AAgent }> = ({ agent }) => {
  if (agent.connected) return <p className="text-xs text-emerald-400">Connected</p>;
  const seen = formatServerDateTime(agent.connection_seen_at);
  return (
    <p className="text-xs text-amber-400">
      Not connected{agent.connection_error ? `: ${agent.connection_error}` : ''} · {seen ? `last seen ${seen}` : 'never seen yet'}
    </p>
  );
};

/** Lets a paired Janus ask this one too. This instance opens the connection, so it needs no public address. */
const InboundForm: React.FC<{ agent: A2AAgent; onSaved: () => void; onCancel: () => void }> = ({ agent, onSaved, onCancel }) => {
  const [selected, setSelected] = useState(agent.inbound?.allowed_tool_ids ?? []);
  const [tier, setTier] = useState<AnswerTier>(agent.inbound?.auto_tier ?? 'pointer');
  const tools = useQuery({ queryKey: ['a2a-peer-tools'], queryFn: async () => (await a2aPeersApi.shareableTools()).data });
  const save = useMutation({
    mutationFn: () => a2aApi.setInbound(agent.id, { enabled: true, allowed_tool_ids: selected, auto_tier: tier }),
    onSuccess: onSaved,
  });
  return (
    <form className="space-y-3 rounded-lg bg-black/10 p-3" onSubmit={(event) => { event.preventDefault(); save.mutate(); }}>
      <div className="flex items-center gap-1">
        <p className="text-sm font-medium">Questions from {agent.name}</p>
        <HelpTip label={`Questions from ${agent.name}`}>
          This Janus collects the questions itself, so it needs no public address. They only read, at most 30 a day.
        </HelpTip>
      </div>
      {tools.isError && <p className="text-sm text-red-400">The tools to share are unavailable.</p>}
      <ToolPicker tools={tools.data ?? []} selected={selected} onChange={setSelected} legend={`What ${agent.name} may read`} />
      <TierSelect id={`a2a-inbound-tier-${agent.id}`} value={tier} onChange={setTier} />
      <div className="flex gap-2">
        <Button type="submit" size="sm" isLoading={save.isPending}>{agent.inbound?.enabled ? 'Save' : 'Allow questions'}</Button>
        <Button type="button" size="sm" variant="ghost" onClick={onCancel}>Cancel</Button>
      </div>
      {save.isError && <p className="text-sm text-red-400">{errorMessage(save.error)}</p>}
    </form>
  );
};

/** "May ask me too" for a paired Janus: off until the owner chose what to share. */
const InboundSection: React.FC<{ agent: A2AAgent; onChanged: () => void }> = ({ agent, onChanged }) => {
  const [editing, setEditing] = useState(false);
  const inbound = agent.inbound;
  const stop = useMutation({
    mutationFn: () => a2aApi.setInbound(agent.id, { enabled: false, allowed_tool_ids: inbound?.allowed_tool_ids ?? [], auto_tier: inbound?.auto_tier ?? 'pointer' }),
    onSuccess: () => { setEditing(false); onChanged(); },
  });
  return (
    <div className="space-y-2 border-t border-white/10 pt-2" data-testid={`a2a-inbound-${agent.id}`}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <p className="text-sm font-medium">May ask me too: {inbound?.enabled ? 'on' : 'off'}</p>
          {inbound?.enabled && <ConnectionStatus agent={agent} />}
          {inbound?.enabled && !inbound.allowed_tool_ids?.length && <p className="text-xs text-amber-400">Nothing shared: every question is refused.</p>}
        </div>
        <div className="flex flex-wrap gap-2">
          <Button size="sm" variant="ghost" aria-expanded={editing} onClick={() => setEditing((current) => !current)}>{inbound?.enabled ? 'What it may read' : 'Allow…'}</Button>
          {inbound?.enabled && <Button size="sm" variant="secondary" isLoading={stop.isPending} onClick={() => stop.mutate()}>Stop</Button>}
        </div>
      </div>
      {editing && <InboundForm agent={agent} onSaved={() => { setEditing(false); onChanged(); }} onCancel={() => setEditing(false)} />}
      {stop.isError && <p className="text-sm text-red-400">{errorMessage(stop.error)}</p>}
    </div>
  );
};

/** A paired Janus that holds a connection to this one: it has no address, card or credential to manage here. */
const ConnectedAgentRow: React.FC<{ agent: A2AAgent; onChanged: () => void }> = ({ agent, onChanged }) => {
  const toggle = useMutation({ mutationFn: () => a2aApi.update(agent.id, { enabled: !agent.enabled }), onSuccess: onChanged });
  return (
    <li className="space-y-2 rounded-lg border border-white/10 p-3" data-testid={`a2a-agent-${agent.id}`}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="flex items-center gap-1">
            <p className="font-medium">{agent.name}</p>
            <HelpTip label={agent.name}>A paired Janus that connects by itself. Its owner decides what it answers.</HelpTip>
          </div>
          <ConnectionStatus agent={agent} />
          {!agent.connected && <p className="text-xs text-gray-400">Questions wait up to eight days until it is back.</p>}
        </div>
        <Button size="sm" variant={agent.enabled ? 'secondary' : 'primary'} isLoading={toggle.isPending} onClick={() => toggle.mutate()}>{agent.enabled ? 'Switch off' : 'Switch on'}</Button>
      </div>
      {toggle.isError && <p className="text-sm text-red-400">{errorMessage(toggle.error)}</p>}
    </li>
  );
};

/** What the fetched card says, or why the agent cannot be used yet. */
const CardSummary: React.FC<{ agent: A2AAgent }> = ({ agent }) => (
  <>
    {agent.rpc_url ? (
      <p className="text-xs text-gray-400">
        Card: {agent.card_name}
        {agent.protocol_version ? ` · A2A ${agent.protocol_version}` : ''}
        {agent.token_configured ? ' · bearer token saved' : ''}{agent.pairing_configured ? ' · paired (token renewed automatically)' : ''}
      </p>
    ) : (
      <p className="text-xs text-amber-400">No agent card yet{agent.last_error ? `: ${agent.last_error}` : ''}</p>
    )}
    {agent.rpc_url && agent.last_error && <p className="text-xs text-amber-400">Not usable yet: {agent.last_error}</p>}
  </>
);

const AgentRow: React.FC<{ agent: A2AAgent; onChanged: () => void }> = ({ agent, onChanged }) => {
  const [editing, setEditing] = useState(false);
  const toggle = useMutation({ mutationFn: () => a2aApi.update(agent.id, { enabled: !agent.enabled }), onSuccess: onChanged });
  const refresh = useMutation({ mutationFn: () => a2aApi.refresh(agent.id), onSuccess: onChanged });
  const remove = useMutation({ mutationFn: () => a2aApi.remove(agent.id), onSuccess: onChanged });
  const error = toggle.error ?? refresh.error ?? remove.error;
  return (
    <li className="space-y-2 rounded-lg border border-white/10 p-3" data-testid={`a2a-agent-${agent.id}`}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="font-medium">{agent.name}</p>
          <p className="truncate text-xs text-gray-500">{agent.base_url}</p>
          <CardSummary agent={agent} />
        </div>
        <div className="flex flex-wrap gap-2">
          <Button size="sm" variant={agent.enabled ? 'secondary' : 'primary'} disabled={!agent.rpc_url} isLoading={toggle.isPending} onClick={() => toggle.mutate()}>
            {agent.enabled ? 'Switch off' : 'Switch on'}
          </Button>
          <Button size="sm" variant="ghost" icon={<RefreshCw size={14} />} isLoading={refresh.isPending} onClick={() => refresh.mutate()}>Refresh card</Button>
          <Button size="sm" variant="ghost" icon={<KeyRound size={14} />} aria-expanded={editing} onClick={() => setEditing((current) => !current)}>New credential</Button>
          <Button size="sm" variant="ghost" icon={<Trash2 size={14} />} isLoading={remove.isPending} onClick={() => remove.mutate()} aria-label={`Remove ${agent.name}`}>Remove</Button>
        </div>
      </div>
      {editing && <NewCredentialForm agent={agent} onSaved={() => { setEditing(false); onChanged(); }} onCancel={() => setEditing(false)} />}
      {agent.pairing_configured && <InboundSection agent={agent} onChanged={onChanged} />}
      {agent.skills.length > 0 && (
        <details className="text-xs text-gray-400">
          <summary>Skills the agent advertises (its own description, unverified)</summary>
          <ul className="mt-1 list-disc pl-5">
            {agent.skills.map((skill) => <li key={skill.name}><span className="text-gray-300">{skill.name}</span>{skill.description ? `: ${skill.description}` : ''}</li>)}
          </ul>
        </details>
      )}
      {error && <p className="text-sm text-red-400">{errorMessage(error)}</p>}
    </li>
  );
};

/** The add-agent form: a bearer token, or a pairing secret from another Janus. */
const AddAgentForm: React.FC<{ onAdded: () => void; onCancel: () => void }> = ({ onAdded, onCancel }) => {
  const [form, setForm] = useState(EMPTY_FORM);
  const create = useMutation({
    mutationFn: () => a2aApi.create({ name: form.name.trim(), base_url: form.base_url.trim(), ...credentialPayload(form) }),
    onSuccess: () => { setForm(EMPTY_FORM); onAdded(); },
  });
  const pairing = form.credential === 'pairing';
  return (
    <form className="space-y-4" onSubmit={(event) => { event.preventDefault(); create.mutate(); }}>
      <div className="grid gap-4 md:grid-cols-2">
        <Input label="Name" required maxLength={80} value={form.name} onChange={(event) => setForm({ ...form, name: event.target.value })} />
        <Input label="Agent URL" required type="url" placeholder="https://agent.example.com" value={form.base_url} onChange={(event) => setForm({ ...form, base_url: event.target.value })} />
      </div>
      <CredentialFields group="a2a-credential" value={form} tokenOptional onChange={(credential) => setForm({ ...form, ...credential })} />
      <div className="flex gap-2">
        <Button type="submit" size="sm" isLoading={create.isPending} disabled={!form.name.trim() || !form.base_url.trim() || (pairing && !form.secret.trim())}>Add and fetch card</Button>
        <Button type="button" size="sm" variant="ghost" onClick={onCancel}>Cancel</Button>
      </div>
      {create.isError && <p className="text-sm text-red-400">{errorMessage(create.error)}</p>}
    </form>
  );
};

/** Questions whose answers Janus still waits for, e.g. until the other instance's owner approves them. */
const PendingAnswers: React.FC<{ names: Record<number, string> }> = ({ names }) => {
  const pending = useQuery({ queryKey: ['a2a-pending'], queryFn: async () => (await a2aApi.pending()).data });
  return (
    <>
        {pending.data && pending.data.length > 0 && (
          <div className="mt-4 space-y-2" data-testid="a2a-pending">
            <p className="text-sm font-medium">Waiting for answers</p>
            <ul className="space-y-1 text-sm">
              {pending.data.map((row) => (
                <li key={row.id} className="rounded-lg bg-black/10 px-3 py-2">
                  <span className="text-gray-400">{names[row.agent_id] ?? 'Remote agent'}: </span>{row.prompt}
                  <span className="block text-xs text-gray-500">Janus checks again {formatServerDateTime(row.next_check_at)} and posts the answer in the main chat.{row.last_error ? ` Last check failed: ${row.last_error}` : ''}</span>
                </li>
              ))}
            </ul>
          </div>
        )}
    </>
  );
};

/** Remote A2A agents Janus may ask for help from chat (JAN-404). */
export const A2AAgentManager: React.FC = () => {
  const queryClient = useQueryClient();
  const [showForm, setShowForm] = useState(false);
  const { data, isLoading, isError } = useQuery({ queryKey: ['a2a-agents'], queryFn: async () => (await a2aApi.list()).data, refetchInterval: (query) => (query.state.data?.some((agent) => agent.connects_itself || agent.inbound?.enabled) ? 15_000 : false) });
  const refresh = () => {
    queryClient.invalidateQueries({ queryKey: ['a2a-agents'] });
    queryClient.invalidateQueries({ queryKey: ['a2a-pending'] });
  };
  const names = Object.fromEntries((data ?? []).map((agent) => [agent.id, agent.name]));

  return (
    <Card>
      <CardHeader>
        <div className="flex items-start justify-between gap-4">
          <div>
            <div className="flex items-center gap-1">
              <h2 className="flex items-center gap-2 text-lg font-bold"><Bot size={18} /> Remote agents</h2>
              <HelpTip label="Remote agents">
                Other agents (A2A protocol) Janus can ask for help in chat. You approve every prompt before it is sent.
              </HelpTip>
            </div>
          </div>
          <Button size="sm" icon={<Plus size={15} />} onClick={() => setShowForm((current) => !current)}>Add remote agent</Button>
        </div>
      </CardHeader>
      {showForm && (
        <CardContent className="border-b border-white/10">
          <AddAgentForm onAdded={() => { setShowForm(false); refresh(); }} onCancel={() => setShowForm(false)} />
        </CardContent>
      )}
      <CardContent>
        {isLoading && <p className="text-sm text-gray-400">Loading remote agents…</p>}
        {isError && <p className="text-sm text-red-400">Remote agents are unavailable.</p>}
        {data && data.length === 0 && <p className="text-sm text-gray-500">No remote agents yet.</p>}
        {data && data.length > 0 && <ul className="space-y-3">{data.map((agent) => {
          const Row = agent.connects_itself ? ConnectedAgentRow : AgentRow;
          return <Row key={agent.id} agent={agent} onChanged={refresh} />;
        })}</ul>}
        <PendingAnswers names={names} />
      </CardContent>
    </Card>
  );
};
