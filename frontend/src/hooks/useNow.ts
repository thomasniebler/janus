import { useEffect, useState } from 'react';

const REFRESH_MS = 15_000;

/** The current time, refreshed often enough for a clock without a second hand. */
export const useNow = (): Date => {
  const [now, setNow] = useState(() => new Date());
  useEffect(() => {
    const timer = window.setInterval(() => setNow(new Date()), REFRESH_MS);
    return () => window.clearInterval(timer);
  }, []);
  return now;
};
