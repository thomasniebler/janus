import React, { useMemo, useState } from 'react';
import { ChevronDown, Shield } from 'lucide-react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { mcpApi } from '../../api';
import type { components } from '../../generated/api';
import type { ToolPolicyChanges } from '../../types';
import { PHONE_MEDIA_QUERY, useMediaQuery } from '../../hooks/useMediaQuery';
import { ConfirmDialog } from '../ui/ConfirmDialog';
import { HelpTip } from '../ui/HelpTip';
import { CategorySettings } from './CategorySettings';
import { ToolLegend, ToolLine } from './ToolLine';
import { groupTools, type MCPToolCategory } from './toolGroups';
import { errorMessage, isShown, notConnectedMessage, sharedNotConnected, type PolicyTool } from './toolPolicyShared';

type ToolPolicyModes = components['schemas']['ToolPolicyModes'];
type ToolPolicyModesChanges = components['schemas']['ToolPolicyModesUpdate'];

const writeWarning = (tool: PolicyTool) =>
  `Janus will be able to use "${tool.display_name}" (${tool.description}) with nobody watching. ` +
  'Every run still records which tools it used.';


const ALLOW_ALL_UNATTENDED_WARNING =
  'Every tool runs in triggers, automations, and background tasks with nobody watching, unless the tool or its ' +
  'category is switched Off: Janus can send mail and WhatsApp messages, write to GitHub, Linear, and Jira, generate ' +
  '(paid) images, and call your remote MCP tools without asking. Every run still records which tools it used.';
const ALLOW_ALL_CHAT_WARNING =
  'No tool asks for your OK in chat any more: Janus sends mail and messages and writes to your integrations as ' +
  'soon as it decides to. Tools or categories set to Ask every time or Off in chat keep that setting.';

/** The two blanket modes (JAN-359): per-tool switches, or allow everything. */
const PolicyModes: React.FC = () => {
  const queryClient = useQueryClient();
  const { data } = useQuery({
    queryKey: ['tool-policy-modes'],
    queryFn: async () => (await mcpApi.getPolicyModes()).data,
  });
  const mutation = useMutation({
    mutationFn: async (changes: ToolPolicyModesChanges) => (await mcpApi.setPolicyModes(changes)).data,
    onSuccess: (modes: ToolPolicyModes) => {
      queryClient.setQueryData(['tool-policy-modes'], modes);
      return queryClient.invalidateQueries({ queryKey: ['mcp-registry'] });
    },
  });
  const [pending, setPending] = useState<ToolPolicyModesChanges | null>(null);
  if (!data) return null;

  const select = (key: 'unattended_mode' | 'chat_mode', value: string) => {
    const changes = { [key]: value === 'allow_all' ? 'allow_all' : 'per_tool' } as ToolPolicyModesChanges;
    if (value === 'allow_all') setPending(changes);
    else mutation.mutate(changes);
  };

  return (
    <div className="mb-4 space-y-2 rounded-xl border border-white/10 p-3 md:p-4" aria-label="Permission modes">
      <div className="flex items-center gap-1">
        <p className="text-sm font-semibold">All tools at once</p>
        <HelpTip label="All tools at once">
          <p>
            <em>Allow everything</em> also opens image generation and your remote MCP tools to unattended runs. Tools
            and categories you switched off stay off.
          </p>
          <p>Page actions, UI blocks and drafting automations stay chat only. Background tasks still only read.</p>
        </HelpTip>
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <label className="w-20 text-xs md:w-28 text-gray-400" htmlFor="mode-unattended">
          Unattended
        </label>
        <select
          id="mode-unattended"
          className="rounded-lg border border-white/10 bg-black/20 px-2 py-1 text-sm max-md:max-w-52"
          value={data.unattended_mode}
          disabled={mutation.isPending}
          onChange={(event) => select('unattended_mode', event.target.value)}
        >
          <option value="per_tool">Per tool (below)</option>
          <option value="allow_all">Allow everything</option>
        </select>
        {data.unattended_mode === 'allow_all' && (
          <span className="text-[10px] uppercase text-amber-400">every tool runs unattended</span>
        )}
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <label className="w-20 text-xs md:w-28 text-gray-400" htmlFor="mode-chat">
          In chat
        </label>
        <select
          id="mode-chat"
          className="rounded-lg border border-white/10 bg-black/20 px-2 py-1 text-sm max-md:max-w-52"
          value={data.chat_mode}
          disabled={mutation.isPending}
          onChange={(event) => select('chat_mode', event.target.value)}
        >
          <option value="per_tool">Per tool (below)</option>
          <option value="allow_all">Allow all without asking</option>
        </select>
        {data.chat_mode === 'allow_all' && (
          <span className="text-[10px] uppercase text-amber-400">no approval cards</span>
        )}
      </div>
      {mutation.isError && (
        <p className="text-sm text-red-400" role="alert">
          {errorMessage(mutation.error)}
        </p>
      )}
      <ConfirmDialog
        isOpen={pending !== null}
        title={pending?.unattended_mode ? 'Allow everything unattended?' : 'Allow all tools in chat without asking?'}
        message={pending?.unattended_mode ? ALLOW_ALL_UNATTENDED_WARNING : ALLOW_ALL_CHAT_WARNING}
        confirmLabel="Allow"
        tone="warning"
        onConfirm={() => {
          if (pending) mutation.mutate(pending);
          setPending(null);
        }}
        onCancel={() => setPending(null)}
      />
    </div>
  );
};

/**
 * Per built-in tool: may unattended runs use it (JAN-255), and, for a tool that asks before every call,
 * does it ask, run without asking, or stay out of chat (JAN-306, JAN-359)? The blanket modes sit on top.
 */
export const ToolPermissions: React.FC<{ tools: PolicyTool[]; categories: MCPToolCategory[] }> = ({
  tools,
  categories,
}) => {
  const queryClient = useQueryClient();
  const groups = useMemo(() => groupTools(tools.filter((tool) => isShown(tool)), categories), [tools, categories]);
  const mutation = useMutation({
    mutationFn: ({ toolId, changes }: { toolId: string; changes: ToolPolicyChanges }) =>
      mcpApi.setToolPolicy(toolId, changes),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['mcp-registry'] }),
  });

  // The full list is some twenty screens long on a phone, so its categories start folded there.
  const isPhone = useMediaQuery(PHONE_MEDIA_QUERY);

  // A non-read tool waiting for the user to confirm unattended use (JAN-275).
  const [pendingTool, setPendingTool] = useState<PolicyTool | null>(null);

  const change = (tool: PolicyTool, allowed: boolean) => {
    if (allowed && tool.operation !== 'read') {
      setPendingTool(tool);
      return;
    }
    mutation.mutate({ toolId: tool.id, changes: { unattended_allowed: allowed } });
  };

  const confirmPending = () => {
    if (pendingTool) mutation.mutate({ toolId: pendingTool.id, changes: { unattended_allowed: true } });
    setPendingTool(null);
  };

  return (
    <div>
      <div className="mb-3 flex items-center gap-2">
        <Shield size={16} className="text-blue-300" />
        <span className="text-xs font-bold uppercase tracking-wider text-gray-400">Built-in Janus tools</span>
        <HelpTip label="Built-in Janus tools">
          <p>
            <strong>Unattended</strong>: what Janus does with nobody watching, such as triggers, automations and
            background tasks. A tool that is off is refused there, unless you picked it on a trigger of your own.
          </p>
          <p>
            <strong>In chat</strong>: tools with big effects ask before every call. <em>Always allow</em> stops the
            asking, <em>Off in chat</em> hides the tool. All other tools just run.
          </p>
        </HelpTip>
      </div>
      <PolicyModes />
      {mutation.isError && (
        <p className="mb-3 text-sm text-red-400" role="alert">
          {errorMessage(mutation.error)}
        </p>
      )}
      <ToolLegend />
      <ul className="space-y-2.5 md:space-y-6" aria-label="Built-in tool permissions">
        {groups.map(({ category, services }) => (
          <li key={category.id}>
            <details key={String(isPhone)} open={!isPhone} className="group">
              <summary className="flex cursor-pointer list-none items-baseline gap-2 border-b border-white/10 pb-1.5 [&::-webkit-details-marker]:hidden">
                <ChevronDown size={14} className="shrink-0 self-center text-gray-400 transition-transform group-not-open:-rotate-90" aria-hidden="true" />
                <h3 className="shrink-0 text-base font-semibold">{category.name}</h3>
                <span className="min-w-0 text-xs text-gray-400 max-md:truncate">{category.description}</span>
              </summary>
              <CategorySettings category={category} tools={services.flatMap((service) => service.tools)} />
              <ul className="mt-3 space-y-3">
                {services.map((service) => {
                  const shared = sharedNotConnected(service.tools);
                  return (
                  <li key={service.name} className="overflow-hidden rounded-xl border border-white/10">
                    <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1 bg-white/[0.03] px-3 py-2 md:px-4 md:py-3">
                      <h4 className="text-sm font-semibold">{service.name}</h4>
                      {shared && <span className="text-xs text-amber-400">{notConnectedMessage(shared)}</span>}
                    </div>
                    <ul className="divide-y divide-white/10 border-t border-white/10">
                      {service.tools.map((tool) => (
                        <ToolLine
                          key={tool.id}
                          tool={tool}
                          busy={mutation.isPending && mutation.variables?.toolId === tool.id}
                          onChat={(mode) => mutation.mutate({ toolId: tool.id, changes: { chat_mode: mode } })}
                          onUnattended={(allowed) => change(tool, allowed)}
                          onReset={(changes) => mutation.mutate({ toolId: tool.id, changes })}
                          cardSaysNotConnected={shared !== null}
                        />
                      ))}
                    </ul>
                  </li>
                  );
                })}
              </ul>
            </details>
          </li>
        ))}
      </ul>
      <ConfirmDialog
        isOpen={pendingTool !== null}
        title="Allow unattended use?"
        message={pendingTool ? writeWarning(pendingTool) : null}
        confirmLabel="Allow"
        tone="warning"
        onConfirm={confirmPending}
        onCancel={() => setPendingTool(null)}
      />
    </div>
  );
};

