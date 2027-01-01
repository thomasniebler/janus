/** Take the number off the app's icon whenever Janus is opened; the next notification sets it again. */
export const clearBadgeWhenOpened = (): void => {
  const clear = () => {
    if (document.visibilityState === 'visible') void navigator.clearAppBadge?.().catch(() => undefined);
  };
  document.addEventListener('visibilitychange', clear);
  clear();
};
