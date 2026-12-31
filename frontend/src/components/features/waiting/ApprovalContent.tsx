import React from 'react';

import type { ApprovalDetail } from '../../../lib/waitingApi';
import { argumentLines } from './waitingText';

/** Exactly what an approval would do: every argument of the call, as plain text. */
export const ApprovalContent: React.FC<{ approval: ApprovalDetail }> = ({ approval }) => (
  <div className="space-y-2 rounded-2xl bg-gray-500/10 px-3.5 py-2.5 text-[15px] uiv2:rounded-none uiv3:rounded-md uiv4:bg-v4-surface uiv5:rounded-none uiv5:border-l-2 uiv5:border-v5-line uiv5:bg-transparent">
    <dl className="max-h-72 space-y-1.5 overflow-y-auto" tabIndex={0} aria-label="What it would do">
      {argumentLines(approval.args).map(({ label, value }) => (
        <div key={label} className="sm:flex sm:gap-3">
          <dt className="shrink-0 text-sm opacity-75 sm:w-28">{label}</dt>
          <dd className="min-w-0 whitespace-pre-wrap [overflow-wrap:anywhere]">{value}</dd>
        </div>
      ))}
    </dl>
    <p className="text-sm opacity-75">{approval.reason}</p>
  </div>
);
