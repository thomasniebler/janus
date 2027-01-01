import React, { useState } from 'react';
import { useMutation, useQuery } from '@tanstack/react-query';

import { plannerSuggestionBulkApi } from '../../../plannerSuggestionsApi';
import { ConfirmDialog } from '../../ui/ConfirmDialog';

const linkClass = 'text-sm font-semibold underline underline-offset-2 disabled:opacity-50';

/**
 * Clears a long list of suggestions at once: the older copies of duplicates, or all of them.
 * Skipping never changes the plan; absent while fewer than two suggestions wait.
 */
export const SuggestionTidy: React.FC<{ count: number; onSkipped: () => Promise<unknown> | void }> = ({ count, onSkipped }) => {
  const [isAsking, setIsAsking] = useState(false);
  const duplicates = useQuery({
    queryKey: ['planner', 'suggestions', 'duplicates', count],
    queryFn: async () => (await plannerSuggestionBulkApi.duplicates()).data.duplicates,
    enabled: count > 1,
  });
  const skipDuplicates = useMutation({ mutationFn: () => plannerSuggestionBulkApi.dismissDuplicates(), onSuccess: onSkipped });
  const skipAll = useMutation({ mutationFn: () => plannerSuggestionBulkApi.dismiss({ all_pending: true }), onSuccess: onSkipped });
  if (count < 2) return null;
  const isBusy = skipDuplicates.isPending || skipAll.isPending;
  const copies = duplicates.data ?? 0;

  return (
    <div className="mt-2 flex flex-wrap items-center gap-4">
      {copies > 0 && (
        <button type="button" className={linkClass} disabled={isBusy} onClick={() => skipDuplicates.mutate()}>
          Skip {copies} duplicate{copies === 1 ? '' : 's'}
        </button>
      )}
      <button type="button" className={linkClass} disabled={isBusy} onClick={() => setIsAsking(true)}>
        Skip all
      </button>
      {(skipDuplicates.isError || skipAll.isError) && (
        <span role="alert" className="text-sm text-red-600 dark:text-red-400">That did not work. Please try again.</span>
      )}
      <ConfirmDialog
        isOpen={isAsking}
        title="Skip all suggestions?"
        message={`All ${count} suggestions leave this list. Your plan is not changed, and Janus can bring them back if you ask.`}
        confirmLabel="Skip all"
        tone="warning"
        onCancel={() => setIsAsking(false)}
        onConfirm={() => {
          setIsAsking(false);
          skipAll.mutate();
        }}
      />
    </div>
  );
};
