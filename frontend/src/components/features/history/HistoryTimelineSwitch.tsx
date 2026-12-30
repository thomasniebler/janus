import React, { useState } from 'react';
import { History } from 'lucide-react';

import { Card } from '../../ui/Card';
import { HelpTip } from '../../ui/HelpTip';
import { useHistorySettings } from './timelineLayout';

/** The switch of the History page: off, the page is gone and nothing is read for it. */
export const HistoryTimelineSwitch: React.FC = () => {
  const { query, mutation } = useHistorySettings();
  // What was pressed shows in the same render; the stored value takes over once it is known.
  const [pressed, setPressed] = useState<boolean | null>(null);
  const isOn = pressed ?? query.data?.enabled ?? false;
  return (
    <Card className="space-y-2 p-4 md:p-6">
      <div className="flex items-center gap-2">
        <History size={18} aria-hidden="true" />
        <h2 className="text-lg font-semibold">History page</h2>
        <HelpTip label="About the History page">
          A page of its own with your topics as bars over time and the decisions made in them. While it is on, the utility model reads your main chat and
          threads to note decisions; with a cloud utility model, that text is sent to its provider. Switched off, the page is gone and nothing is read. The
          chat and what Janus remembers do not depend on it.
        </HelpTip>
      </div>
      <label className="flex items-center gap-2 text-sm">
        <input
          type="checkbox"
          checked={isOn}
          disabled={query.isLoading}
          onChange={(event) => {
            setPressed(event.target.checked);
            mutation.mutate(event.target.checked, { onSettled: () => setPressed(null) });
          }}
        />
        Show the History page and note decisions for it
      </label>
      {mutation.isError && (
        <p role="alert" className="text-sm text-red-600 dark:text-red-400">
          The switch could not be saved.
        </p>
      )}
    </Card>
  );
};
