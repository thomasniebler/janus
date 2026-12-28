import React from 'react';

import type { StatsSummary } from '../../../types';
import { Card, CardContent, CardHeader } from '../../ui/Card';
import { HelpTip } from '../../ui/HelpTip';
import { percent } from './format';
import { StatTile } from './StatTile';

const formatHours = (hours: number | null): string => {
  if (hours === null) return '';
  if (hours < 1) return ` · median ${Math.round(hours * 60)} min to decide`;
  return ` · median ${hours < 10 ? hours.toFixed(1) : Math.round(hours)} h to decide`;
};

/** How often the user approves what Janus proposes (JAN-371). */
export const ApprovalStatsCard: React.FC<{ approvals: StatsSummary['approvals'] }> = ({ approvals }) => (
  <Card>
    <CardHeader>
      <div className="flex items-center gap-1">
        <h3 className="font-bold">Approvals</h3>
        <HelpTip label="Approvals">
          How many of the proposals you decided on you approved, by the day Janus made them. Near 100% can also mean you
          are not reading them closely.
        </HelpTip>
      </div>
    </CardHeader>
    <CardContent className="space-y-3">
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
        <StatTile
          label="Suggested automations"
          value={percent(approvals.automations.approval_rate)}
          detail={`${approvals.automations.totals.approved} approved · ${approvals.automations.totals.rejected} rejected · ${approvals.automations.totals.proposed} open${formatHours(approvals.automations.median_hours_to_decision)}`}
        />
        <StatTile
          label="Tool approvals in chat"
          value={percent(approvals.chat_tools.approval_rate)}
          detail={`${approvals.chat_tools.totals.approved} allowed · ${approvals.chat_tools.totals.denied} denied · ${approvals.chat_tools.totals.timeout} timed out`}
        />
        <StatTile
          label="Character changes"
          value={percent(approvals.character.approval_rate)}
          detail={`${approvals.character.totals.approved} approved · ${approvals.character.totals.rejected} rejected · ${approvals.character.totals.proposed} open${formatHours(approvals.character.median_hours_to_decision)}`}
        />
      </div>
    </CardContent>
  </Card>
);
