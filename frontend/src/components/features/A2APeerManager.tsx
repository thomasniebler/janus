import React, { useState } from 'react';
import { KeyRound, Plus, RefreshCw, Trash2, Users } from 'lucide-react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { a2aPeersApi } from '../../a2aPeersApi';
import type { A2APeer, A2AShareableTool, AnswerTier } from '../../types';
import { Button } from '../ui/Button';
import { Card, CardContent, CardHeader } from '../ui/Card';
import { ConfirmDialog } from '../ui/ConfirmDialog';
import { Input } from '../ui/Input';
import { HelpTip } from '../ui/HelpTip';
import { formatServerDateTime } from '../../lib/serverTime';
import { TierSelect, ToolPicker } from './A2ASharing';

const errorMessage = (error: unknown): string => {
  if (error && typeof error === 'object' && 'response' in error) {
    const detail = (error as { response?: { data?: { detail?: unknown } } }).response?.data?.detail;
    if (typeof detail === 'string') return detail;
  }
  return 'The peer operation could not be completed.';
};

const formatTime = (value?: string | null) => formatServerDateTime(value) ?? 'never';

/** The pairing secret, shown once after pairing or rotating. */
const SecretNotice: React.FC<{ name: string; secret: string; onDone: () => void }> = ({ name, secret, onDone }) => {
  const [copied, setCopied] = useState(false);
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(secret);
      setCopied(true);
    } catch {
      setCopied(false);
    }
  };
  return (
    <div role="status" className="space-y-2 rounded-lg border border-amber-500/40 bg-amber-500/10 p-3" data-testid="a2a-peer-secret">
      <p className="text-sm font-medium">Pairing secret for {name}. Copy it now: it is not shown again.</p>
      <code className="block select-all break-all rounded bg-black/30 p-2 text-xs">{secret}</code>
      <p className="text-xs text-gray-400">On the other instance, add a remote agent with this instance&apos;s address and paste the secret as its pairing secret.</p>
      <div className="flex gap-2">
        <Button size="sm" variant="secondary" onClick={copy}>{copied ? 'Copied' : 'Copy secret'}</Button>
        <Button size="sm" variant="ghost" onClick={onDone}>Done</Button>
      </div>
    </div>
  );
};

const PeerRow: React.FC<{ peer: A2APeer; tools: A2AShareableTool[]; onChanged: () => void; onSecret: (name: string, secret: string) => void }> = ({ peer, tools, onChanged, onSecret }) => {
  const [editingTools, setEditingTools] = useState(false);
  const [selected, setSelected] = useState(peer.allowed_tool_ids);
  const update = useMutation({ mutationFn: (data: Parameters<typeof a2aPeersApi.update>[1]) => a2aPeersApi.update(peer.id, data), onSuccess: () => { setEditingTools(false); onChanged(); } });
  const rotate = useMutation({ mutationFn: () => a2aPeersApi.rotateSecret(peer.id), onSuccess: (response) => { onSecret(peer.name, response.data.secret); onChanged(); } });
  const [confirmUnpair, setConfirmUnpair] = useState(false);
  const remove = useMutation({ mutationFn: () => a2aPeersApi.remove(peer.id), onSuccess: () => { setConfirmUnpair(false); onChanged(); } });
  const error = update.error ?? rotate.error ?? remove.error;
  const names = Object.fromEntries(tools.map((tool) => [tool.id, tool.name]));
  return (
    <li className="space-y-3 rounded-lg border border-white/10 p-3" data-testid={`a2a-peer-${peer.id}`}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="font-medium">{peer.name}{!peer.enabled && <span className="ml-2 text-xs text-gray-500">switched off</span>}</p>
          <p className="text-xs text-gray-500">Secret {peer.secret_prefix}… · {peer.request_count} questions · last asked {formatTime(peer.last_request_at)}</p>
          <p className="text-xs text-gray-400">May read: {peer.allowed_tool_ids.length ? peer.allowed_tool_ids.map((id) => names[id] ?? id).join(', ') : 'nothing'}</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button size="sm" variant={peer.enabled ? 'secondary' : 'primary'} isLoading={update.isPending && !editingTools} onClick={() => update.mutate({ enabled: !peer.enabled })}>{peer.enabled ? 'Switch off' : 'Switch on'}</Button>
          <Button size="sm" variant="ghost" onClick={() => { setSelected(peer.allowed_tool_ids); setEditingTools((current) => !current); }}>Shared tools</Button>
          <Button size="sm" variant="ghost" icon={<RefreshCw size={14} />} isLoading={rotate.isPending} onClick={() => rotate.mutate()}>New secret</Button>
          <Button size="sm" variant="ghost" icon={<Trash2 size={14} />} isLoading={remove.isPending} onClick={() => setConfirmUnpair(true)} aria-label={`Unpair ${peer.name}`}>Unpair</Button>
        </div>
      </div>
      <TierSelect id={`peer-tier-${peer.id}`} value={peer.auto_tier} disabled={update.isPending} onChange={(tier) => update.mutate({ auto_tier: tier })} />
      {editingTools && (
        <div className="space-y-2">
          <ToolPicker tools={tools} selected={selected} onChange={setSelected} legend={`What ${peer.name} may read`} />
          <Button size="sm" isLoading={update.isPending} onClick={() => update.mutate({ allowed_tool_ids: selected })}>Save shared tools</Button>
        </div>
      )}
      {error && <p className="text-sm text-red-400">{errorMessage(error)}</p>}
      <ConfirmDialog
        isOpen={confirmUnpair}
        title={`Unpair ${peer.name}?`}
        message="Its secret and live tokens stop working at once, and its questions, waiting ones included, are deleted."
        confirmLabel="Unpair"
        tone="warning"
        onConfirm={() => remove.mutate()}
        onCancel={() => setConfirmUnpair(false)}
      />
    </li>
  );
};

const EMPTY_FORM = { name: '', tools: [] as string[], tier: 'pointer' as AnswerTier };

/** Peers (usually other Janus instances) that may ask this instance questions over A2A. */
export const A2APeerManager: React.FC = () => {
  const queryClient = useQueryClient();
  const [form, setForm] = useState(EMPTY_FORM);
  const [showForm, setShowForm] = useState(false);
  const [secret, setSecret] = useState<{ name: string; secret: string } | null>(null);
  const peers = useQuery({ queryKey: ['a2a-peers'], queryFn: async () => (await a2aPeersApi.list()).data });
  const tools = useQuery({ queryKey: ['a2a-peer-tools'], queryFn: async () => (await a2aPeersApi.shareableTools()).data });
  const refresh = () => {
    queryClient.invalidateQueries({ queryKey: ['a2a-peers'] });
    // Unpairing deletes the peer's questions: the queue and the Settings badge change with it.
    queryClient.invalidateQueries({ queryKey: ['a2a-peer-questions'] });
  };
  const create = useMutation({
    mutationFn: () => a2aPeersApi.create({ name: form.name.trim(), allowed_tool_ids: form.tools, auto_tier: form.tier }),
    onSuccess: (response) => { setSecret({ name: response.data.peer.name, secret: response.data.secret }); setForm(EMPTY_FORM); setShowForm(false); refresh(); },
  });

  return (
    <Card>
      <CardHeader>
        <div className="flex items-start justify-between gap-4">
          <div>
            <div className="flex items-center gap-1">
              <h2 className="flex items-center gap-2 text-lg font-bold"><Users size={18} /> Janus peers</h2>
              <HelpTip label="Janus peers">
                Other Janus instances that may ask this one questions. They only read the tools you share. Answers above their automatic tier need your approval.
              </HelpTip>
            </div>
          </div>
          <Button size="sm" icon={<Plus size={15} />} onClick={() => setShowForm((current) => !current)}>Pair a peer</Button>
        </div>
      </CardHeader>
      {secret && <CardContent className="border-b border-white/10"><SecretNotice name={secret.name} secret={secret.secret} onDone={() => setSecret(null)} /></CardContent>}
      {showForm && (
        <CardContent className="border-b border-white/10">
          <form className="space-y-4" onSubmit={(event) => { event.preventDefault(); create.mutate(); }}>
            <Input label="Peer name" required maxLength={80} placeholder="Work laptop, or a colleague's name" value={form.name} onChange={(event) => setForm({ ...form, name: event.target.value })} />
            <ToolPicker tools={tools.data ?? []} selected={form.tools} onChange={(ids) => setForm({ ...form, tools: ids })} legend="What this peer may read" />
            <TierSelect id="new-peer-tier" value={form.tier} onChange={(tier) => setForm({ ...form, tier })} />
            <div className="flex gap-2">
              <Button type="submit" size="sm" icon={<KeyRound size={14} />} isLoading={create.isPending} disabled={!form.name.trim()}>Pair and show secret</Button>
              <Button type="button" size="sm" variant="ghost" onClick={() => setShowForm(false)}>Cancel</Button>
            </div>
            {create.isError && <p className="text-sm text-red-400">{errorMessage(create.error)}</p>}
          </form>
        </CardContent>
      )}
      <CardContent>
        {peers.isLoading && <p className="text-sm text-gray-400">Loading peers…</p>}
        {peers.isError && <p className="text-sm text-red-400">Peers are unavailable.</p>}
        {peers.data && peers.data.length === 0 && <p className="text-sm text-gray-500">No peers yet. This instance answers nobody.</p>}
        {peers.data && peers.data.length > 0 && (
          <ul className="space-y-3">
            {peers.data.map((peer) => <PeerRow key={peer.id} peer={peer} tools={tools.data ?? []} onChanged={refresh} onSecret={(name, value) => setSecret({ name, secret: value })} />)}
          </ul>
        )}
      </CardContent>
    </Card>
  );
};
