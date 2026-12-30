import React from 'react';
import { Link } from 'react-router-dom';

import { useSidePanel } from '../side-panel/sidePanel';
import { artifactPath } from './artifactWords';

/** Opens an artifact beside the chat, or on its page where a chat has no panel. */
export const OpenArtifact: React.FC<{ id: number; label?: string; className: string }> = ({ id, label, className }) => {
  const panel = useSidePanel();
  return panel ? (
    <button type="button" aria-label={label} onClick={() => panel.openArtifact(id)} className={className}>
      Open
    </button>
  ) : (
    <Link to={artifactPath(id)} aria-label={label} className={className}>
      Open
    </Link>
  );
};
