import React from 'react';
import { Link } from 'react-router-dom';

import type { TurnSource } from '../../contexts/chatSession';

const LINK_CLASS = 'underline underline-offset-2 hover:no-underline';

const Where: React.FC<{ source: TurnSource }> = ({ source }) => {
  if (source.conversation_id !== null && source.conversation_id !== undefined) {
    const label = source.kind === 'fact' ? 'the chat I learned it in' : 'the original';
    return <Link to={`/chat?conversation=${source.conversation_id}`} className={LINK_CLASS} aria-label={`Open ${label}: ${source.text}`}>Open {label}</Link>;
  }
  return source.kind === 'fact' ? <Link to="/memory" className={LINK_CLASS}>In my memory</Link> : null;
};

const Group: React.FC<{ title: string; sources: TurnSource[] }> = ({ title, sources }) =>
  sources.length === 0 ? null : (
    <div>
      <p className="font-medium">{title}</p>
      <ul className="mt-1 space-y-1">
        {sources.map((source) => (
          <li key={`${source.kind}:${source.id}`} className="break-words">
            {source.text} <Where source={source} />
          </li>
        ))}
      </ul>
    </div>
  );

/**
 * What Janus looked up about the user for the latest reply: memory facts and lines of finished work, each with a way
 * to where it comes from. Facts of the memory index are in every reply and are not listed.
 */
export const TurnSources: React.FC<{ sources: TurnSource[] | undefined }> = ({ sources }) => {
  if (!sources || sources.length === 0) return null;
  return (
    <div className="space-y-2" data-testid="turn-sources">
      <Group title="Facts I looked up in my memory" sources={sources.filter((source) => source.kind === 'fact')} />
      <Group title="Finished work I looked up" sources={sources.filter((source) => source.kind === 'history')} />
    </div>
  );
};
