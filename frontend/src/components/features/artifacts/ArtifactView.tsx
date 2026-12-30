import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { ExternalLink, Trash2 } from 'lucide-react';
import { useLocation, useNavigate } from 'react-router-dom';

import { useChatSession } from '../../../contexts/chatSession';
import { useConfirmDialog } from '../../../hooks/useConfirmDialog';
import { artifactsApi, type ArtifactContent, type ArtifactDetail, type ArtifactVersion } from '../../../lib/artifactsApi';
import { formatServerDateTime } from '../../../lib/serverTime';
import { IMAGE_URL_PATTERN } from '../../../lib/uiBlocks';
import { Badge } from '../../ui/Badge';
import { Button } from '../../ui/Button';
import { JanusMarkdown } from '../JanusMarkdown';
import { TopicChip } from '../topics/TopicChip';
import { UIBlockView } from '../ui-blocks/UIBlockView';
import { ARTIFACTS_KEY, artifactQueryKey, artifactVersionQueryKey, kindOf } from './artifactWords';

const MUTED = 'text-xs text-gray-500 dark:text-gray-400';
const GOOGLE_FILE = /^https:\/\/docs\.google\.com\//;

const Preview: React.FC<{ content: ArtifactContent; title: string }> = ({ content, title }) => {
  if (content.text !== null) {
    return (
      <div className="prose prose-sm max-w-none break-words rounded-2xl border border-gray-200 bg-white/70 p-4 dark:prose-invert dark:border-gray-700 dark:bg-gray-900/60">
        <JanusMarkdown>{content.text}</JanusMarkdown>
      </div>
    );
  }
  if (content.block) return <UIBlockView block={content.block} />;
  if (content.image_url && IMAGE_URL_PATTERN.test(content.image_url)) {
    return <img src={content.image_url} alt={title} className="max-w-full rounded-2xl border border-gray-200 dark:border-gray-700" />;
  }
  return <p className={MUTED}>There is no preview of this version. Open the file to see it.</p>;
};

const versionTitle = ({ number, note }: ArtifactVersion): string => (note ? `Version ${number}, ${note}` : `Version ${number}`);

const Versions: React.FC<{ versions: ArtifactVersion[]; shown: number; onShow: (number: number) => void }> = ({ versions, shown, onShow }) => (
  <ul aria-label="Versions" className="space-y-2">
    {versions.map((version) => (
      <li key={version.number}>
        <button
          type="button"
          aria-pressed={version.number === shown}
          onClick={() => onShow(version.number)}
          className="flex w-full items-center gap-3 rounded-2xl border border-gray-100 bg-white/60 px-3 py-2 text-left transition-colors hover:border-primary/60 dark:border-gray-800 dark:bg-gray-900/40"
        >
          <span className="min-w-0 flex-1">
            <span className="block break-words text-sm font-semibold">{versionTitle(version)}</span>
            <span className={MUTED}>
              {formatServerDateTime(version.created_at)}
              {version.source && `, from “${version.source.title}”`}
            </span>
          </span>
          {version.number === shown && <Badge variant="success">Shown</Badge>}
        </button>
      </li>
    ))}
  </ul>
);

interface ArtifactViewProps {
  id: number;
  /** After the wish for a change was started in the chat input. */
  onAsked?: () => void;
  onDeleted: () => void;
}

const useDelete = (artifact: ArtifactDetail, onDeleted: () => void) => {
  const queryClient = useQueryClient();
  const { confirm, dialog } = useConfirmDialog();
  const remove = useMutation({
    mutationFn: () => artifactsApi.remove(artifact.id),
    onSuccess: () => {
      onDeleted();
      return Promise.all([[ARTIFACTS_KEY], ['topic-contents']].map((queryKey) => queryClient.invalidateQueries({ queryKey })));
    },
  });
  const ask = () =>
    confirm({
      title: `Delete “${artifact.title}”?`,
      message: artifact.external_url
        ? 'Janus forgets the file and its versions. The file itself stays in your Google Drive.'
        : 'The artifact and all its versions are deleted.',
      confirmLabel: 'Delete',
      tone: 'warning',
      onConfirm: remove.mutate,
    });
  return { ask, dialog, remove };
};

const Loaded: React.FC<Omit<ArtifactViewProps, 'id'> & { artifact: ArtifactDetail }> = ({ artifact, onAsked, onDeleted }) => {
  const [chosen, setChosen] = useState<number | null>(null);
  const { setDraft } = useChatSession();
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const { ask, dialog, remove } = useDelete(artifact, onDeleted);
  // A version that was dropped meanwhile falls back to the newest one.
  const shown = artifact.versions.some((version) => version.number === chosen) && chosen ? chosen : artifact.version;
  const { data: content, isError } = useQuery({
    queryKey: artifactVersionQueryKey(artifact.id, shown),
    queryFn: async () => (await artifactsApi.version(artifact.id, shown)).data,
    staleTime: Infinity,
  });
  const file = GOOGLE_FILE.test(artifact.external_url ?? '') ? artifact.external_url : null;
  const { name } = kindOf(artifact.kind);

  const askForChange = () => {
    setDraft(`Please change artifact ${artifact.id}: `);
    onAsked?.();
    if (pathname !== '/chat') navigate('/chat');
  };

  return (
    <article aria-label={artifact.title} className="space-y-4">
      <header>
        <p className={MUTED}>Artifact, {name}</p>
        <h2 className="break-words text-lg font-bold">{artifact.title}</h2>
      </header>
      {content && <Preview content={content} title={artifact.title} />}
      {isError && <p role="alert" className="text-sm text-red-500">This version could not be loaded. Try again in a moment.</p>}
      {file && <p className={MUTED}>This is how Janus left the file. What you changed yourself since then is only in Google.</p>}
      <div className="flex flex-wrap gap-2">
        {file && (
          <a
            href={file}
            target="_blank"
            rel="noreferrer"
            className="inline-flex min-h-10 items-center gap-2 rounded-xl bg-primary px-4 text-sm font-medium text-white hover:opacity-90 uiv4:bg-v4-yellow uiv4:text-v4-ink"
          >
            {artifact.kind === 'google_doc' ? 'Open in Google Docs' : 'Open in Google Sheets'} <ExternalLink size={14} aria-hidden="true" />
          </a>
        )}
        <Button type="button" variant="outline" onClick={askForChange}>
          Ask for a change
        </Button>
        <Button type="button" variant="outline" aria-label={`Delete ${artifact.title}`} onClick={ask} isLoading={remove.isPending} icon={<Trash2 size={14} className="text-red-500" />}>
          Delete
        </Button>
      </div>
      {remove.isError && <p role="alert" className="text-sm text-red-500">It could not be deleted. Try again.</p>}
      <section aria-label="Belongs to" className="space-y-2">
        <h3 className="text-sm font-bold">Belongs to</h3>
        <TopicChip topic={artifact.topic} item={{ kind: 'artifact', id: artifact.id }} />
      </section>
      <section aria-label="All versions" className="space-y-2">
        <h3 className="text-sm font-bold">Versions</h3>
        <Versions versions={artifact.versions} shown={shown} onShow={setChosen} />
      </section>
      {dialog}
    </article>
  );
};

/** One artifact: what it looks like, what it belongs to, and its versions. */
export const ArtifactView: React.FC<ArtifactViewProps> = ({ id, ...handlers }) => {
  const { data, isError } = useQuery({
    queryKey: artifactQueryKey(id),
    queryFn: async () => (await artifactsApi.get(id)).data,
    retry: false,
  });
  if (data) return <Loaded artifact={data} {...handlers} />;
  return isError ? (
    <p role="alert" className="text-sm text-gray-500 dark:text-gray-400">This artifact could not be loaded. It may have been deleted.</p>
  ) : (
    <p className={MUTED}>Loading the artifact…</p>
  );
};
