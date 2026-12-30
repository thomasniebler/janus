import React from 'react';
import { Link } from 'react-router-dom';

import { formatServerDateTime } from '../../../lib/serverTime';
import type { ArtifactSummary } from '../../../lib/topicLinksApi';
import { artifactPath, kindOf } from './artifactWords';

/** Artifacts as lines that lead to their pages. */
export const ArtifactRows: React.FC<{ artifacts: ArtifactSummary[]; showTopic?: boolean }> = ({ artifacts, showTopic = false }) => (
  <ul aria-label="Artifacts" className="space-y-2">
    {artifacts.map(({ id, kind, title, version, updated_at, topic }) => {
      const { name, icon: Icon } = kindOf(kind);
      return (
        <li key={id}>
          <Link
            to={artifactPath(id)}
            className="flex items-center gap-3 rounded-2xl border border-gray-100 bg-white/60 px-3 py-2 transition-colors hover:border-primary/60 dark:border-gray-800 dark:bg-gray-900/40"
          >
            <Icon size={16} className="shrink-0 text-primary" aria-hidden="true" />
            <span className="min-w-0">
              <span className="block break-words text-sm font-semibold">{title}</span>
              <span className="text-xs text-gray-500 dark:text-gray-400">
                {[name, `version ${version}`, formatServerDateTime(updated_at), showTopic && topic?.title].filter(Boolean).join(', ')}
              </span>
            </span>
          </Link>
        </li>
      );
    })}
  </ul>
);
