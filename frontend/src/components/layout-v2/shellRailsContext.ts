import { createContext, useContext } from 'react';

/** The sidebar a page can fill: `left` for page-level navigation, `right` for page-level context. */
export type ShellRailSide = 'left' | 'right';

export type ShellRailSlots = Record<ShellRailSide, HTMLElement | null>;

export const NO_SHELL_RAIL_SLOTS: ShellRailSlots = { left: null, right: null };

/** Provided by the UIv2 shell with the DOM nodes of the sidebars it currently shows. */
export const ShellRailsContext = createContext<ShellRailSlots>(NO_SHELL_RAIL_SLOTS);

/** Whether the shell currently shows a sidebar on `side` for the page to fill. */
export const useHasShellRail = (side: ShellRailSide): boolean => useContext(ShellRailsContext)[side] !== null;
