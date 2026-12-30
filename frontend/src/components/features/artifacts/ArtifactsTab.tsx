import React, { useState } from 'react';
import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { ArrowLeft } from 'lucide-react';
import { useSearchParams } from 'react-router-dom';

import { artifactsApi } from '../../../lib/artifactsApi';
import { Button } from '../../ui/Button';
import { Card } from '../../ui/Card';
import { Input } from '../../ui/Input';
import { ArtifactRows } from './ArtifactRows';
import { ArtifactView } from './ArtifactView';
import { artifactListQueryKey } from './artifactWords';

const ArtifactList: React.FC = () => {
  const [text, setText] = useState('');
  const { data, isError } = useQuery({
    queryKey: artifactListQueryKey(text.trim()),
    queryFn: async () => (await artifactsApi.list(text.trim())).data,
    placeholderData: keepPreviousData,
  });
  const empty = text.trim()
    ? 'No artifact has this in its title.'
    : 'Nothing here yet. When Janus writes you a letter, draws a picture or makes a Google file, you find it here, also after the chat is gone.';
  return (
    <Card className="space-y-4 p-4 md:p-5">
      <Input aria-label="Search artifacts" placeholder="Search by title" value={text} onChange={(event) => setText(event.target.value)} />
      {isError && <p role="alert" className="text-sm text-red-500">Your artifacts could not be loaded. Try again in a moment.</p>}
      {data?.length === 0 && <p className="text-sm text-gray-500 dark:text-gray-400">{empty}</p>}
      {data && data.length > 0 && <ArtifactRows artifacts={data} showTopic />}
    </Card>
  );
};

/** The Artifacts tab of Memory: everything Janus made, or the one named in the address. */
export const ArtifactsTab: React.FC = () => {
  const [searchParams, setSearchParams] = useSearchParams();
  const id = Number(searchParams.get('artifact'));
  const showAll = () => setSearchParams({ tab: 'artifacts' });
  if (!Number.isInteger(id) || id < 1) return <ArtifactList />;
  return (
    <div className="space-y-4">
      <Button type="button" variant="ghost" size="sm" onClick={showAll} icon={<ArrowLeft size={14} />}>
        All artifacts
      </Button>
      <Card className="p-4 md:p-5">
        <ArtifactView key={id} id={id} onDeleted={showAll} />
      </Card>
    </div>
  );
};
