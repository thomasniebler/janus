import React from 'react';
import { Eye, Lock, Pencil, RotateCcw, Wrench } from 'lucide-react';
import type { ToolPolicyChanges } from '../../types';
import { Button } from '../ui/Button';
import { hasChatSwitch, notConnectedMessage, type PolicyTool } from './toolPolicyShared';

/** Which switches carry the tool's own stored setting, and the PUT body that clears exactly those (a locked unattended switch is never sent). */
const resetFor = (tool: PolicyTool): ToolPolicyChanges | null => {
  const unattendedChanged = !tool.locked_reason && tool.unattended_source === 'tool';
  const chatChanged = hasChatSwitch(tool) && tool.chat_source === 'tool';
  if (!unattendedChanged && !chatChanged) return null;
  return {
    ...(unattendedChanged ? { unattended_allowed: null } : {}),
    ...(chatChanged ? { chat_mode: null } : {}),
  };
};

export type ChatSwitchMode = 'ask' | 'always' | 'off';
const toChatSwitchMode = (value: string | undefined): ChatSwitchMode =>
  value === 'off' || value === 'always' ? value : 'ask';

/** "In chat" for one tool: Ask every time / Always allow / Off in chat, or a plain "Allowed" for tools that never ask. */
const ChatSwitch: React.FC<{ tool: PolicyTool; busy: boolean; onChange: (mode: ChatSwitchMode) => void }> = ({
  tool,
  busy,
  onChange,
}) => {
  if (!hasChatSwitch(tool)) {
    return (
      <p className="text-xs text-gray-500" aria-label={`In chat: ${tool.display_name}`}>
        In chat: Allowed
      </p>
    );
  }
  return (
    <div className="flex items-center gap-2">
      <label className="text-xs text-gray-400" htmlFor={`chat-${tool.id}`}>
        In chat
      </label>
      <select
        id={`chat-${tool.id}`}
        aria-label={`In chat: ${tool.display_name}`}
        className="rounded-lg border border-white/10 bg-black/20 px-2 py-1 text-sm"
        value={toChatSwitchMode(tool.chat_mode)}
        disabled={busy}
        onChange={(event) => onChange(toChatSwitchMode(event.target.value))}
      >
        <option value="ask">Ask every time</option>
        <option value="always">Always allow</option>
        <option value="off">Off in chat</option>
      </select>
    </div>
  );
};

/** What a line does: read (eye), write (pencil), both (eye and pencil), or administer (wrench). */
const OPERATIONS: Record<string, { label: string; icons: React.ElementType[]; color: string }> = {
  read: { label: 'read', icons: [Eye], color: 'text-sky-300' },
  write: { label: 'write', icons: [Pencil], color: 'text-orange-300' },
  mixed: { label: 'read / write', icons: [Eye, Pencil], color: 'text-violet-300' },
  admin: { label: 'admin', icons: [Wrench], color: 'text-gray-300' },
};

/** Risk by colour and by word, so the colour never carries the meaning alone. */
const RISK_STYLES: Record<string, string> = {
  low: 'border-emerald-500/40 bg-emerald-500/10 text-emerald-300',
  medium: 'border-amber-500/40 bg-amber-500/10 text-amber-300',
  high: 'border-red-500/40 bg-red-500/10 text-red-300',
};

const OperationBadge: React.FC<{ operation: string }> = ({ operation }) => {
  const { label, icons, color } = OPERATIONS[operation] ?? { label: operation, icons: [], color: 'text-gray-300' };
  return (
    <span className={`inline-flex items-center gap-1 text-[11px] uppercase tracking-wide ${color}`}>
      {icons.map((Icon, index) => (
        <Icon key={index} size={13} aria-hidden="true" />
      ))}
      {label}
    </span>
  );
};

const RiskBadge: React.FC<{ risk: string }> = ({ risk }) => (
  <span
    className={`rounded-full border px-2 py-px text-[11px] ${RISK_STYLES[risk] ?? 'border-white/15 text-gray-300'}`}
  >
    {risk} risk
  </span>
);

export const ToolLegend: React.FC = () => (
  <div className="mb-4 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-gray-400" aria-label="Legend">
    {['read', 'write', 'mixed'].map((operation) => (
      <OperationBadge key={operation} operation={operation} />
    ))}
    {['low', 'medium', 'high'].map((risk) => (
      <RiskBadge key={risk} risk={risk} />
    ))}
  </div>
);

/** Why a line is locked, where its value comes from, and what the modes change about it. */
const ToolNotices: React.FC<{ tool: PolicyTool; cardSaysNotConnected: boolean }> = ({ tool, cardSaysNotConnected }) => {
  const allowed = tool.unattended_allowed ?? false;
  return (
    <>
      {tool.locked_reason && (
        <p className="mt-1 flex items-start gap-1.5 text-xs text-gray-400" aria-label={`Unattended: ${tool.display_name}`}>
          <Lock size={13} className="mt-0.5 shrink-0" /> {tool.locked_reason}
        </p>
      )}
      {(tool.unattended_source === 'category' || (hasChatSwitch(tool) && tool.chat_source === 'category')) && (
        <p className="mt-1 text-xs text-gray-500">Set by the category&apos;s general settings.</p>
      )}
      {tool.connected === false && !cardSaysNotConnected && (
        <p className="mt-1 text-xs text-amber-400">{notConnectedMessage(tool)}</p>
      )}
      {tool.effective_unattended_allowed && !allowed && (
        <p className="mt-1 text-xs text-amber-400">Allowed unattended by “Allow everything”.</p>
      )}
      {hasChatSwitch(tool) && tool.chat_mode === 'ask' && tool.effective_chat_asks === false && (
        <p className="mt-1 text-xs text-amber-400">Runs in chat without asking (“Allow all”).</p>
      )}
      {!!tool.withheld_unattended_tools?.length && (
        <p className="mt-1 text-xs text-gray-500">
          Triggers Janus schedules itself never get: {tool.withheld_unattended_tools.join(', ')}.
        </p>
      )}
    </>
  );
};

/** One capability of a service card: what it does and its own In chat and Unattended switches. */
export const ToolLine: React.FC<{
  tool: PolicyTool;
  busy: boolean;
  onChat: (mode: ChatSwitchMode) => void;
  onUnattended: (allowed: boolean) => void;
  onReset: (changes: ToolPolicyChanges) => void;
  /** The card header already says the service is not connected, so the line does not repeat it. */
  cardSaysNotConnected: boolean;
}> = ({ tool, busy, onChat, onUnattended, onReset, cardSaysNotConnected }) => {
  const allowed = tool.unattended_allowed ?? false;
  const resetChanges = resetFor(tool);
  return (
    <li className="flex flex-col gap-2 px-3 py-2 md:flex-row md:gap-3 md:px-4 md:py-3 md:items-start md:justify-between">
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center gap-2">
          <h5 className="text-sm font-semibold">{tool.capability}</h5>
          <OperationBadge operation={tool.operation} />
          <RiskBadge risk={tool.risk_level} />
        </div>
        <p className="break-words text-xs text-gray-400 md:mt-1 md:text-sm">{tool.description}</p>
        <ToolNotices tool={tool} cardSaysNotConnected={cardSaysNotConnected} />
      </div>
      <div className="flex shrink-0 flex-wrap items-center gap-x-4 gap-y-1 md:flex-col md:items-end">
        {tool.always_on ? (
          <p className="text-xs text-gray-500" aria-label={`Always included: ${tool.display_name}`}>
            Always included
          </p>
        ) : (
          <ChatSwitch tool={tool} busy={busy} onChange={onChat} />
        )}
        {!tool.locked_reason && !tool.always_on && (
          <div className="flex items-center gap-2">
            <label className="text-xs text-gray-400" htmlFor={`unattended-${tool.id}`}>
              Unattended
            </label>
            <select
              id={`unattended-${tool.id}`}
              aria-label={`Unattended: ${tool.display_name}`}
              className="rounded-lg border border-white/10 bg-black/20 px-2 py-1 text-sm"
              value={allowed ? 'allowed' : 'off'}
              disabled={busy}
              onChange={(event) => onUnattended(event.target.value === 'allowed')}
            >
              <option value="allowed">Allowed</option>
              <option value="off">Off</option>
            </select>
          </div>
        )}
        {resetChanges && (
          <div className="flex items-center gap-2">
            <span className="text-[10px] uppercase text-amber-400">changed</span>
            <Button
              size="sm"
              variant="ghost"
              icon={<RotateCcw size={13} />}
              aria-label={`Reset ${tool.display_name}`}
              disabled={busy}
              onClick={() => onReset(resetChanges)}
            >
              Reset
            </Button>
          </div>
        )}
      </div>
    </li>
  );
};
