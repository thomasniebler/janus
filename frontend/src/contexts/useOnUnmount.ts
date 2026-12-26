import { useEffect, useRef } from 'react';

/** Runs the latest `cleanup` when the component goes away. */
export const useOnUnmount = (cleanup: () => void) => {
  const cleanupRef = useRef(cleanup);
  useEffect(() => {
    cleanupRef.current = cleanup;
  });
  useEffect(() => () => cleanupRef.current(), []);
};
