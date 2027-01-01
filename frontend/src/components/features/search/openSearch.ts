/** Opens the search field from anywhere: a button in a menu needs no access to its state. */
const OPEN_SEARCH_EVENT = 'janus:open-search';

export const openSearch = (): void => {
  window.dispatchEvent(new Event(OPEN_SEARCH_EVENT));
};

/** Calls `onOpen` whenever something asks for the search field; returns how to stop listening. */
export const onOpenSearch = (onOpen: () => void): (() => void) => {
  window.addEventListener(OPEN_SEARCH_EVENT, onOpen);
  return () => window.removeEventListener(OPEN_SEARCH_EVENT, onOpen);
};
