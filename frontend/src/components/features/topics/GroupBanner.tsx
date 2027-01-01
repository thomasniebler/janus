import React, { useState } from 'react';

import type { GroupSuggestion } from '../../../lib/topicsOverview';
import { Button } from '../../ui/Button';
import { suggestionText } from './topicWords';

const LATER_KEY = 'janus.knowledge-groups.later';

const readLater = (): string | null => {
  try {
    return window.localStorage.getItem(LATER_KEY);
  } catch {
    return null;
  }
};

const writeLater = (value: string) => {
  try {
    window.localStorage.setItem(LATER_KEY, value);
  } catch {
    // Without storage the offer is simply shown again.
  }
};

/** Janus offers to sort the list; after "Not now" one line of it stays. */
export const GroupBanner: React.FC<{ suggestions: GroupSuggestion[]; onReview: () => void }> = ({ suggestions, onReview }) => {
  const newest = String(Math.max(0, ...suggestions.map((row) => row.id)));
  const [later, setLater] = useState(readLater);
  if (suggestions.length === 0) return null;
  if (later === newest) {
    return (
      <button type="button" className="px-2 py-1 text-left text-sm text-primary hover:underline" onClick={onReview}>
        Look at the suggested groups
      </button>
    );
  }
  return (
    <section aria-label="Suggested groups" className="space-y-3 rounded-xl border border-primary/40 bg-primary/5 p-3 text-sm">
      <div className="space-y-1">
        <h3 className="font-semibold">I can sort this list</h3>
        <p>{suggestionText(suggestions)}</p>
      </div>
      <div className="flex flex-wrap gap-2">
        <Button type="button" size="sm" onClick={onReview}>
          Look at it
        </Button>
        <Button
          type="button"
          size="sm"
          variant="outline"
          onClick={() => {
            writeLater(newest);
            setLater(newest);
          }}
        >
          Not now
        </Button>
      </div>
    </section>
  );
};
