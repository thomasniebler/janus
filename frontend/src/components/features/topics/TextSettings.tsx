import React from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';

import { wikiApi } from '../../../api';
import { useConfirmDialog } from '../../../hooks/useConfirmDialog';
import type { WikiSynthesisStatus } from '../../../types';
import { Card } from '../../ui/Card';
import { HelpTip } from '../../ui/HelpTip';

const cloudWarning = (model: string) =>
  `Wiki synthesis sends the passages and memory facts behind your topics and entities (from mail, chats, calendar, tasks, and ` +
  `documents) to ${model}. Turn it on?`;

/** The Wiki synthesis switch (JAN-244); it shares the knowledge budget shown on the Search and connections page. */
export const TextSettings: React.FC = () => {
  const queryClient = useQueryClient();
  const { confirm, dialog } = useConfirmDialog();
  const { data: status, isError } = useQuery<WikiSynthesisStatus>({
    queryKey: ['wiki-synthesis'],
    queryFn: async () => (await wikiApi.getSynthesis()).data,
  });
  const mutation = useMutation({
    mutationFn: (enabled: boolean) => wikiApi.updateSynthesis(enabled),
    onSuccess: (response) => queryClient.setQueryData(['wiki-synthesis'], response.data),
  });
  if (isError) {
    return (
      <Card className="p-4 md:p-6">
        <p className="text-sm text-red-600 dark:text-red-400" role="alert">
          Could not load the wiki settings.
        </p>
      </Card>
    );
  }
  if (!status) return null;
  return (
    <Card className="p-4 md:p-6 flex flex-col md:flex-row md:items-center justify-between gap-4">
      <div>
        <div className="flex items-center gap-1">
          <h3 className="text-lg font-bold">Wiki synthesis</h3>
          <HelpTip label="Wiki synthesis">
            Every hour, {status.model} updates pages whose sources changed. Pages you edited get proposals instead.
          </HelpTip>
        </div>
        <p className="text-sm text-gray-500 dark:text-gray-400 mt-1">
          {status.tokens_used.toLocaleString('en-US')} of {status.monthly_token_budget.toLocaleString('en-US')} tokens used
          in {status.period}
        </p>
        {status.is_cloud && (
          <p className="mt-2 text-xs rounded-xl p-3 bg-amber-50 text-amber-700 dark:bg-amber-900/20 dark:text-amber-300">
            {status.model} is a cloud model: with synthesis on, the passages and memory facts behind your pages go to that provider.
          </p>
        )}
      </div>
      <label className="flex items-center gap-2 text-sm font-medium shrink-0">
        <input
          type="checkbox"
          aria-label="Wiki synthesis"
          checked={status.enabled}
          disabled={mutation.isPending}
          onChange={(event) => {
            const enabled = event.target.checked;
            if (enabled && status.is_cloud) {
              confirm({
                title: 'Send passages to a cloud model?',
                message: cloudWarning(status.model),
                confirmLabel: 'Turn on',
                tone: 'warning',
                onConfirm: () => mutation.mutate(enabled),
              });
              return;
            }
            mutation.mutate(enabled);
          }}
        />
        {status.enabled ? 'On' : 'Off'}
      </label>
      {dialog}
    </Card>
  );
};
