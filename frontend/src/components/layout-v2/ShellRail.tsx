import React, { useContext } from 'react';
import { createPortal } from 'react-dom';

import { ShellRailsContext, type ShellRailSide } from './shellRailsContext';

/**
 * Renders `children` into the shell's sidebar on `side` when the shell offers one
 * (UIv2 on wide screens), and `fallback` everywhere else (other shells, narrow
 * viewports), so a page keeps a single copy of the content in either case.
 */
export const ShellRail: React.FC<{
  side: ShellRailSide;
  children: React.ReactNode;
  fallback?: React.ReactNode;
}> = ({ side, children, fallback = null }) => {
  const slot = useContext(ShellRailsContext)[side];
  return slot ? createPortal(children, slot) : <>{fallback}</>;
};
