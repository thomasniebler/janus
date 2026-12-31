import React from 'react';

import { OWL_IN_BAR_MEDIA_QUERY, useMediaQuery } from '../../hooks/useMediaQuery';
import { useOwlStatus } from '../features/now/useOwlStatus';
import { OwlLine } from '../features/waiting/OwlLine';
import { FacetOwl, type FacetShell } from '../ui/FacetOwl';

const BAND_CLASSES: Record<FacetShell, string> = {
  v1: 'border-b-2 border-[rgba(99,160,255,0.24)] bg-[rgba(6,18,54,0.72)]',
  v2: 'border-b-2 border-v2-accent bg-[rgba(5,9,12,0.9)] font-terminal text-v2-text',
  v3: 'border-b-[3px] border-v3-border-bright bg-[#140a07] font-typewriter text-v3-text',
  v5: 'border-b border-v5-line bg-v5-bg text-v5-text',
};

interface OwlBandProps {
  shell: FacetShell;
  /** Where a shell put this one: `bar` shows from `md`, `page` below it. Absent: always shown. */
  place?: 'bar' | 'page';
  className?: string;
  /** Classes of the row inside, to line it up with the shell's content. */
  rowClassName?: string;
}

/**
 * The owl of UIv1 to UIv3 looking over the edge of the page, next to a line that says what it
 * wants. Shorter on phones. UIv4 draws its own in its header.
 */
export const OwlBand: React.FC<OwlBandProps> = ({ shell, place, className = '', rowClassName = '' }) => {
  const owl = useOwlStatus();
  const isInBar = useMediaQuery(OWL_IN_BAR_MEDIA_QUERY);
  if (place && (place === 'bar') !== isInBar) return null;
  return (
    <div data-testid="owl-band" className={`relative ${BAND_CLASSES[shell]} ${className}`}>
      <div className={`mx-auto flex h-14 w-full items-end justify-between gap-4 px-4 sm:px-6 md:h-[84px] lg:px-8 ${rowClassName}`}>
        <OwlLine owl={owl} className="min-w-0 self-center truncate text-base font-semibold md:text-xl" />
        <FacetOwl shell={shell} mood={owl.mood} time={owl.now} count={owl.count} className="block w-[84px] shrink-0 md:w-32" />
      </div>
    </div>
  );
};
