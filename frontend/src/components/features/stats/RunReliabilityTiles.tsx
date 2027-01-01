import React from 'react';

import type { StatsSummary } from '../../../types';
import { StatTile } from './StatTile';

type Triggers = StatsSummary['triggers'];

const percent = (rate: number | null | undefined): string => (rate === null || rate === undefined ? 'n/a' : `${Math.round(rate * 100)}%`);

/** How well unattended work carries itself: follow-ups Janus set for itself, and runs that were interrupted. */
export const RunReliabilityTiles: React.FC<{ triggers: Triggers }> = ({ triggers }) => {
  const followUps = triggers.follow_ups;
  const interrupted = triggers.interrupted;
  if (!followUps || !interrupted) return null;
  return (
    <div className="grid grid-cols-1 gap-3 md:grid-cols-2" data-testid="run-reliability">
      <StatTile
        label="Follow-ups completed"
        value={followUps.scheduled ? `${followUps.completed} of ${followUps.scheduled}` : 'None set'}
        detail={
          followUps.scheduled
            ? `${percent(followUps.completion_rate)} of those that ended · ${followUps.given_up} given up · ${followUps.cancelled} cancelled · ${followUps.pending} still to come`
            : 'Runs Janus scheduled for itself to finish something later.'
        }
      />
      <StatTile
        label="Interrupted runs recovered"
        value={interrupted.runs ? `${interrupted.recovered} of ${interrupted.runs}` : 'None interrupted'}
        detail={
          interrupted.runs
            ? `${percent(interrupted.recovery_rate)} of those that ended · ${interrupted.given_up} given up · ${interrupted.pending} still trying · ${interrupted.retried_by_hand} tried again by hand`
            : 'Runs that needed more than one attempt or were tried again by hand.'
        }
      />
    </div>
  );
};
