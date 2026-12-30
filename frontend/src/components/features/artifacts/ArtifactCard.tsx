import React from 'react';
import { useQuery } from '@tanstack/react-query';

import { artifactsApi } from '../../../lib/artifactsApi';
import { formatServerDateTime } from '../../../lib/serverTime';
import type { ArtifactUIBlock } from '../../../lib/uiBlocks';
import { TopicChip } from '../topics/TopicChip';
import { BlockFrame } from '../ui-blocks/BlockFrame';
import { BUTTON_CLASS, FIRST_CLASS } from '../ui-blocks/answerButtons';
import { OpenArtifact } from './OpenArtifact';
import { artifactQueryKey, kindOf } from './artifactWords';

/** What Janus made in this reply, with the way to it. A deleted artifact keeps its line. */
export const ArtifactCard: React.FC<{ block: ArtifactUIBlock }> = ({ block }) => {
  const { data, isError } = useQuery({
    queryKey: artifactQueryKey(block.artifact_id),
    queryFn: async () => (await artifactsApi.get(block.artifact_id)).data,
    retry: false,
  });
  const { name, icon: Icon } = kindOf(block.kind);
  const title = data?.title ?? block.title;
  const made = data?.versions.find((version) => version.number === block.artifact_version);
  const isOlder = data !== undefined && data.version > block.artifact_version;
  return (
    <BlockFrame kind={`Artifact, ${name}`}>
      <div className="flex items-center gap-3">
        <span className="flex h-12 w-12 shrink-0 items-center justify-center rounded-xl bg-primary/10 text-primary uiv2:rounded-none uiv3:rounded-md">
          <Icon size={22} aria-hidden="true" />
        </span>
        <div className="min-w-0 flex-1">
          <p className="text-xs text-gray-500 dark:text-gray-400">Artifact, {name}</p>
          <p className="break-words font-semibold">{title}</p>
          <p className="text-xs text-gray-500 dark:text-gray-400">
            {isError
              ? 'It no longer exists.'
              : [
                  `Version ${block.artifact_version}`,
                  made?.note,
                  made && formatServerDateTime(made.created_at),
                  isOlder && `now at version ${data.version}`,
                ]
                  .filter(Boolean)
                  .join(', ')}
          </p>
          <TopicChip topic={data?.topic} className="mt-1" />
        </div>
        {!isError && <OpenArtifact id={block.artifact_id} label={`Open ${title}`} className={`${BUTTON_CLASS} ${FIRST_CLASS} inline-flex shrink-0 items-center`} />}
      </div>
    </BlockFrame>
  );
};
