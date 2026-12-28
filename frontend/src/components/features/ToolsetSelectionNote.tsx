import React from 'react';

import type { ToolsetSelection } from '../../contexts/chatSession';

export interface ToolsetSelectionNoteProps {
  toolset: ToolsetSelection | null | undefined;
}

/**
 * The tools Janus picked for the current message and why (JAN-300). Shown only when the
 * selection actually narrowed the authorized set; a fallback offers every authorized tool.
 */
export const ToolsetSelectionNote: React.FC<ToolsetSelectionNoteProps> = ({ toolset }) => {
  if (!toolset || !toolset.narrowed || !toolset.tool_ids) return null;
  return (
    <div
      role="note"
      aria-label="Tool selection"
      className="space-y-1 break-words"
    >
      <p>
        <span className="font-medium">
          Tools picked for this message ({toolset.tool_ids.length} of {toolset.authorized_count}):
        </span>{' '}
        {toolset.tool_ids.join(', ')}
      </p>
      {toolset.reason && <p>Why: {toolset.reason}</p>}
      {toolset.widened.length > 0 && <p>Added on request: {toolset.widened.join(', ')}</p>}
      {toolset.trimmed.length > 0 && <p>Not available here, dropped: {toolset.trimmed.join(', ')}</p>}
    </div>
  );
};
