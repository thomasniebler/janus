import React from 'react';
import { BriefingSettings } from './BriefingSettings';
import { SecretarySettings } from './SecretarySettings';
import { VacationSettings } from './VacationSettings';

/** The Daily Briefing settings tab: the briefing card, the Secretary's waking hours and alerts, and vacation mode. */
export const BriefingTab: React.FC = () => (
  <div className="space-y-4 md:space-y-6">
    <BriefingSettings />
    <SecretarySettings />
    <VacationSettings />
  </div>
);
