import React from 'react';
import { RefreshCw } from 'lucide-react';

import { TidyingUp } from '../components/features/waiting/TidyingUp';
import { WaitingGroup } from '../components/features/waiting/WaitingGroup';
import { useWaiting } from '../components/features/waiting/waitingQueries';
import { requestErrorMessage } from '../lib/requestErrors';

/** Everything that waits for the user, answered in place; the owl's line leads here from every page. */
const WaitingPage: React.FC = () => {
  const { data, isLoading, error } = useWaiting();
  const items = data?.items ?? [];
  const blocking = items.filter((item) => item.is_blocking);
  const calm = items.filter((item) => !item.is_blocking);
  return (
    <div className="mx-auto w-full max-w-[1040px] space-y-5">
      <h1 className="px-1 text-2xl font-bold md:text-3xl uiv4:font-semibold">Waiting for you</h1>
      {isLoading && <RefreshCw role="status" aria-label="Loading what waits for you" className="mx-auto animate-spin" />}
      {error && !data && (
        <p role="alert" className="text-red-600 dark:text-red-400">
          {requestErrorMessage(error, 'What waits for you could not be loaded.')}
        </p>
      )}
      {data && items.length === 0 && <p className="px-1 text-lg">Nothing needs you. I will speak up when something comes in.</p>}
      {blocking.length > 0 && (
        <WaitingGroup title="I can’t go on without you" hint="These threads stand still until you answer." items={blocking} />
      )}
      {calm.length > 0 && <WaitingGroup title="When you have a moment" hint="Nothing stands still here." items={calm} />}
      <TidyingUp counts={data?.tidying ?? []} />
    </div>
  );
};

export default WaitingPage;
