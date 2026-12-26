import React, { useCallback, useEffect, useMemo, useState } from 'react';

import {
  DEFAULT_UI_VERSION,
  readForcedUIVersion,
  applyShellClasses,
  applyShellIcon,
  readStoredUIVersion,
  UIVersionContext,
  writeStoredUIVersion,
  type UIVersion,
  type UIVersionContextValue,
} from './uiVersion';

interface UIVersionProviderProps {
  children: React.ReactNode;
  /** Test seam: initial preference when localStorage should not be consulted. */
  initialUIVersion?: UIVersion;
}

/**
 * Owns which app shell is rendered and keeps the `<html>` classes and the favicon in sync.
 *
 * Precedence: a `?ui=` query override wins for the current page load, otherwise the
 * localStorage cache seeds the value and the backend (`/api/auth/me`) reconciles it.
 */
export const UIVersionProvider: React.FC<UIVersionProviderProps> = ({ children, initialUIVersion }) => {
  const forcedUIVersion = useMemo(() => readForcedUIVersion(), []);
  const [preferredUIVersion, setPreferredUIVersion] = useState<UIVersion>(
    () => initialUIVersion ?? readStoredUIVersion() ?? DEFAULT_UI_VERSION
  );

  const uiVersion = forcedUIVersion ?? preferredUIVersion;

  useEffect(() => {
    applyShellClasses(uiVersion);
    applyShellIcon(uiVersion);
  }, [uiVersion]);

  const setUIVersion = useCallback((version: UIVersion) => {
    setPreferredUIVersion(version);
    writeStoredUIVersion(version);
  }, []);

  const value = useMemo<UIVersionContextValue>(
    () => ({ uiVersion, preferredUIVersion, isOverridden: forcedUIVersion !== null, setUIVersion }),
    [uiVersion, preferredUIVersion, forcedUIVersion, setUIVersion]
  );

  return <UIVersionContext.Provider value={value}>{children}</UIVersionContext.Provider>;
};
