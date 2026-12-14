import React, { useContext } from 'react';
import { DEFAULT_UI_VERSION, UI_VERSION_ICONS, UIVersionContext, type UIVersion } from '../../contexts/uiVersion';

interface JanusMarkProps {
  /** Rendered edge length in CSS pixels. */
  size?: number;
  /** Accessible name; omit when adjacent text already names Janus. */
  label?: string;
  /** Pins a shell's colours; by default the mark follows the active shell, like the favicon. */
  version?: UIVersion;
  className?: string;
}

/**
 * The Janus owl. Renders the active shell's favicon file (`UI_VERSION_ICONS`), so the tab
 * icon and the in-app mark never drift apart. Decorative by default.
 */
export const JanusMark: React.FC<JanusMarkProps> = ({ size = 32, label, version, className }) => {
  const activeVersion = useContext(UIVersionContext)?.uiVersion;
  return (
    <img
      src={UI_VERSION_ICONS[version ?? activeVersion ?? DEFAULT_UI_VERSION]}
      width={size}
      height={size}
      alt={label ?? ''}
      aria-hidden={label ? undefined : true}
      draggable={false}
      className={className}
    />
  );
};
