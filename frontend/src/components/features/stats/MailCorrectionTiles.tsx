import React from 'react';

import type { StatsSummary } from '../../../types';
import { StatTile } from './StatTile';

type Mail = StatsSummary['mail'];

const percent = (rate: number | null | undefined): string => (rate === null || rate === undefined ? 'n/a' : `${Math.round(rate * 100)}%`);

/** How well Janus sorts mail, read from where the user moved it. Mail nobody corrected counts as sorted right. */
export const MailCorrectionTiles: React.FC<{ mail: Mail }> = ({ mail }) => {
  const figures = mail.corrections;
  if (!figures) return null;
  const right = figures.shown_as_important - figures.wrongly_shown;
  return (
    <div className="space-y-2" data-testid="mail-corrections">
      <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
        <StatTile
          label="Important mail you kept"
          value={figures.shown_as_important ? `${right} of ${figures.shown_as_important}` : 'None shown'}
          detail={
            figures.shown_as_important
              ? `${percent(figures.shown_rightly_rate)} of what Janus marked important · ${figures.wrongly_shown} you moved away`
              : 'Mail Janus marked important that you left there.'
          }
        />
        <StatTile
          label="Important mail Janus found"
          value={right + figures.missed ? `${right} of ${right + figures.missed}` : 'None yet'}
          detail={
            right + figures.missed
              ? `${percent(figures.found_rate)} · ${figures.missed} you had to mark important yourself`
              : 'Of the mail that turned out important, what Janus had marked so.'
          }
        />
      </div>
      <p className="text-xs text-[var(--ink-soft)]">
        Read from your {figures.corrected} {figures.corrected === 1 ? 'correction' : 'corrections'} in this time. Mail you did not correct counts as sorted right, so these are the best case.
      </p>
    </div>
  );
};
