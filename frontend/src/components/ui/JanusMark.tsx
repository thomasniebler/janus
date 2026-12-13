import React from 'react';

/**
 * The Janus owl, served from `public/assets/janus.svg` so the favicon and the in-app mark
 * stay one file. Decorative by default; pass `label` when the mark stands alone.
 */
export const JANUS_MARK_SRC = '/assets/janus.svg';

interface JanusMarkProps {
  /** Rendered edge length in CSS pixels. */
  size?: number;
  /** Accessible name; omit when adjacent text already names Janus. */
  label?: string;
  className?: string;
}

export const JanusMark: React.FC<JanusMarkProps> = ({ size = 32, label, className }) => (
  <img
    src={JANUS_MARK_SRC}
    width={size}
    height={size}
    alt={label ?? ''}
    aria-hidden={label ? undefined : true}
    draggable={false}
    className={className}
  />
);
