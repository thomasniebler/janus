import React from 'react';

import { OWL_BAND_MEDIA_QUERY, useMediaQuery } from '../../hooks/useMediaQuery';
import { useOwlStatus } from '../features/now/useOwlStatus';
import { OwlLine } from '../features/waiting/OwlLine';
import { FacetOwl, type FacetShell } from '../ui/FacetOwl';
import { SecretOwl } from '../ui/SecretOwl';

const BAND_CLASSES: Record<FacetShell, string> = {
  v1: 'border-b-2 border-[rgba(99,160,255,0.24)] bg-[rgba(6,18,54,0.72)]',
  v2: 'border-b-2 border-v2-accent bg-[rgba(5,9,12,0.9)] font-terminal text-v2-text',
  v3: 'border-b-[3px] border-v3-border-bright bg-[#140a07] font-typewriter text-v3-text',
  v5: 'border-b border-v5-line bg-v5-bg text-v5-text',
};

interface OwlBandProps {
  shell: FacetShell;
  className?: string;
  /** Classes of the row inside, to line it up with the shell's content. */
  rowClassName?: string;
}

/**
 * The owl of UIv1 to UIv3 looking over the edge of the page, next to a line that says what it
 * wants. From `md` up; on a phone `OwlInHeader` takes its place. UIv4 and UIv5 draw their own.
 */
export const OwlBand: React.FC<OwlBandProps> = ({ shell, className = '', rowClassName = '' }) => {
  const owl = useOwlStatus();
  const hasBand = useMediaQuery(OWL_BAND_MEDIA_QUERY);
  if (!hasBand) return null;
  return (
    <div data-testid="owl-band" className={`relative ${BAND_CLASSES[shell]} ${className}`}>
      <div className={`mx-auto flex h-[84px] w-full items-end justify-between gap-4 px-6 lg:px-8 ${rowClassName}`}>
        <OwlLine owl={owl} className="min-w-0 self-center truncate text-xl font-semibold" />
        <SecretOwl mood={owl.mood} className="block w-32 shrink-0">
          {(mood) => <FacetOwl shell={shell} mood={mood} time={owl.now} count={owl.count} className="block w-full" />}
        </SecretOwl>
      </div>
    </div>
  );
};

const HEADER_FONTS: Record<FacetShell, string> = { v1: '', v2: 'font-terminal', v3: 'font-typewriter', v5: '' };

/** The owl and its line inside the header row of UIv1 to UIv3 on a phone, where a band of its own would cost a row. */
export const OwlInHeader: React.FC<{ shell: FacetShell }> = ({ shell }) => {
  const owl = useOwlStatus();
  const hasBand = useMediaQuery(OWL_BAND_MEDIA_QUERY);
  if (hasBand) return null;
  return (
    <div data-testid="owl-band" className={`flex h-full min-w-0 flex-1 items-end justify-between gap-3 ${HEADER_FONTS[shell]}`}>
      <OwlLine owl={owl} className="min-w-0 self-center truncate text-sm font-semibold" />
      <SecretOwl mood={owl.mood} className="block w-[72px] shrink-0">
        {(mood) => <FacetOwl shell={shell} mood={mood} time={owl.now} count={owl.count} className="block w-full" />}
      </SecretOwl>
    </div>
  );
};
