import { useEffect, type RefObject } from 'react';

/** A phone closes the socket of a hidden tab while the chat goes on: when the tab is visible again, connect again. */
export const useReconnectOnReturn = (wasDroppedRef: RefObject<boolean>, reconnect: () => void) => {
  useEffect(() => {
    const onVisible = () => {
      if (document.visibilityState === 'visible' && wasDroppedRef.current) reconnect();
    };
    document.addEventListener('visibilitychange', onVisible);
    return () => document.removeEventListener('visibilitychange', onVisible);
  }, [reconnect, wasDroppedRef]);
};
