import React, { useState } from 'react';
import { Plus, RefreshCw } from 'lucide-react';
import { useSearchParams } from 'react-router-dom';
import { CoachCard } from '../components/features/coaches/CoachCard';
import { CoachCreateForm } from '../components/features/coaches/CoachCreateForm';
import { useCoaches } from '../components/features/coaches/coachQuestions';
import { Button } from '../components/ui/Button';
import { requestErrorMessage } from '../lib/requestErrors';

/** What the way to Polar's consent screen and back ended with. */
const POLAR_RESULTS: Record<string, string> = {
  connected: 'Polar is connected. I take over your runs from now on; earlier ones Polar does not give me.',
  denied: 'Polar is not connected, because you did not allow it.',
  expired: 'That took too long. Please press Connect Polar again.',
  failed: 'Polar did not finish the connection. Please try again.',
};

/** The coaches: what each one asks, how the week goes, and what it changed. */
const CoachesPage: React.FC = () => {
  const { data, isLoading, error } = useCoaches();
  const [isCreating, setIsCreating] = useState(false);
  const coaches = data?.coaches ?? [];
  const [params] = useSearchParams();
  const polarResult = POLAR_RESULTS[params.get('polar') ?? ''];

  return (
    <div className="mx-auto w-full max-w-3xl space-y-4 md:space-y-6">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl md:text-3xl font-bold">Coaches</h1>
        {data && !isCreating && (
          <Button icon={<Plus size={16} aria-hidden />} onClick={() => setIsCreating(true)}>
            New coach
          </Button>
        )}
      </header>
      {polarResult && <p role="status">{polarResult}</p>}
      {isLoading && <RefreshCw role="status" aria-label="Loading coaches" className="mx-auto animate-spin" />}
      {error && !data && (
        <p role="alert" className="text-red-600 dark:text-red-400">
          {requestErrorMessage(error, 'Your coaches could not be loaded.')}
        </p>
      )}
      {data && isCreating && (
        <CoachCreateForm
          googleConnected={data.google_connected}
          driveAllowed={data.drive_allowed}
          onClose={() => setIsCreating(false)}
        />
      )}
      {data && !isCreating && coaches.length === 0 && (
        <p className="text-lg">
          A coach follows your plan with you: it asks one short question in the evening, looks at your week on Sunday, and makes the next one easier when you
          need it. It never adds anything to the plan.
        </p>
      )}
      {coaches.map((coach) => (
        <CoachCard key={coach.id} coach={coach} />
      ))}
    </div>
  );
};

export default CoachesPage;
