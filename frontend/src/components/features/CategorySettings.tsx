import React, { useState } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { mcpApi } from '../../api';
import type { components } from '../../generated/api';
import { ConfirmDialog } from '../ui/ConfirmDialog';
import { HelpTip } from '../ui/HelpTip';
import type { MCPToolCategory } from './toolGroups';
import { errorMessage, type PolicyTool } from './toolPolicyShared';

type CategoryPolicyChanges = components['schemas']['CategoryPolicyUpdate'];

type CategoryScope = 'read' | 'write';
const SCOPE_LABELS: Record<CategoryScope, string> = { read: 'Reading', write: 'Writing and sending' };
const scopeOf = (tool: PolicyTool): CategoryScope => (tool.operation === 'read' ? 'read' : 'write');

const categoryWriteWarning = (category: MCPToolCategory) =>
  `Every ${category.name} tool that writes or sends, and has no setting of its own, will run with nobody watching. ` +
  'Every run still records which tools it used.';

/**
 * A category's general settings: what its reading and its writing tools do unattended and in chat unless a tool
 * has a setting of its own. "Inherit" clears the setting, so the mode and the tool defaults apply.
 */
export const CategorySettings: React.FC<{ category: MCPToolCategory; tools: PolicyTool[] }> = ({ category, tools }) => {
  const queryClient = useQueryClient();
  const mutation = useMutation({
    mutationFn: ({ scope, changes }: { scope: CategoryScope; changes: CategoryPolicyChanges }) =>
      mcpApi.setCategoryPolicy(category.id, scope, changes),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['mcp-registry'] }),
  });
  const [pendingWrite, setPendingWrite] = useState(false);
  const scopes = (['read', 'write'] as const).filter((scope) => tools.some((tool) => scopeOf(tool) === scope));

  return (
    <div
      className="mt-3 space-y-2 rounded-xl border border-dashed border-white/20 p-3 md:p-4"
      aria-label={`${category.name} general settings`}
    >
      <div className="flex items-center gap-1">
        <p className="text-sm font-semibold">{category.name}: general settings</p>
        <HelpTip label={`${category.name} general settings`}>
          For every tool below without a setting of its own. <em>Inherit</em> uses the mode above and the tool&apos;s
          default. <em>In chat</em> only affects tools that ask before every call.
        </HelpTip>
      </div>
      {scopes.map((scope) => {
        const stored = category[scope];
        const label = `${category.name} ${SCOPE_LABELS[scope].toLowerCase()}`;
        const unattended = stored.unattended_allowed == null ? '' : stored.unattended_allowed ? 'allowed' : 'off';
        return (
          <div key={scope} className="flex flex-wrap items-center justify-between gap-1 md:gap-2">
            <span className="text-sm">{SCOPE_LABELS[scope]}</span>
            <div className="grid w-full grid-cols-2 gap-2 md:flex md:w-auto md:items-center md:gap-4">
              <label className="flex flex-col gap-1 text-xs text-gray-400 md:flex-row md:items-center md:gap-2">
                In chat
                <select
                  aria-label={`In chat: ${label}`}
                  className="rounded-lg border border-white/10 bg-black/20 px-2 py-1 text-sm text-gray-200"
                  value={stored.chat_mode ?? ''}
                  disabled={mutation.isPending}
                  onChange={(event) =>
                    mutation.mutate({ scope, changes: { chat_mode: (event.target.value || null) as CategoryPolicyChanges['chat_mode'] } })
                  }
                >
                  <option value="">Inherit</option>
                  <option value="ask">Ask every time</option>
                  <option value="always">Always allow</option>
                  <option value="off">Off in chat</option>
                </select>
              </label>
              <label className="flex flex-col gap-1 text-xs text-gray-400 md:flex-row md:items-center md:gap-2">
                Unattended
                <select
                  aria-label={`Unattended: ${label}`}
                  className="rounded-lg border border-white/10 bg-black/20 px-2 py-1 text-sm text-gray-200"
                  value={unattended}
                  disabled={mutation.isPending}
                  onChange={(event) => {
                    if (event.target.value === 'allowed' && scope === 'write') setPendingWrite(true);
                    else
                      mutation.mutate({
                        scope,
                        changes: { unattended_allowed: event.target.value === '' ? null : event.target.value === 'allowed' },
                      });
                  }}
                >
                  <option value="">Inherit</option>
                  <option value="allowed">Allowed</option>
                  <option value="off">Off</option>
                </select>
              </label>
            </div>
          </div>
        );
      })}
      {mutation.isError && (
        <p className="text-sm text-red-400" role="alert">
          {errorMessage(mutation.error)}
        </p>
      )}
      <ConfirmDialog
        isOpen={pendingWrite}
        title="Allow unattended use?"
        message={categoryWriteWarning(category)}
        confirmLabel="Allow"
        tone="warning"
        onConfirm={() => {
          mutation.mutate({ scope: 'write', changes: { unattended_allowed: true } });
          setPendingWrite(false);
        }}
        onCancel={() => setPendingWrite(false)}
      />
    </div>
  );
};
