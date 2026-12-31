import React from 'react';
import { Link } from 'react-router-dom';

import type { OwlStatus } from '../now/useOwlStatus';

/** What the owl says beside itself; while something waits, the way to the list. */
export const OwlLine: React.FC<{ owl: Pick<OwlStatus, 'line' | 'count'>; className: string }> = ({ owl, className }) =>
  owl.count > 0 ? (
    <Link to="/waiting" title="See what waits for you" className={`${className} underline-offset-4 hover:underline`}>
      {owl.line}
    </Link>
  ) : (
    <p className={className}>{owl.line}</p>
  );
