import { useEffect, type RefObject } from 'react';

/** Calls `onDismiss` on a press outside `ref` or on Escape while `isOpen`. `onDismiss` must be stable. */
export const useDismiss = (ref: RefObject<HTMLElement | null>, isOpen: boolean, onDismiss: () => void): void => {
  useEffect(() => {
    if (!isOpen) return undefined;
    const handlePointerDown = (event: MouseEvent) => {
      if (ref.current && event.target instanceof Node && !ref.current.contains(event.target)) onDismiss();
    };
    const handleEscape = (event: KeyboardEvent) => {
      if (event.key === 'Escape') onDismiss();
    };
    document.addEventListener('mousedown', handlePointerDown);
    document.addEventListener('keydown', handleEscape);
    return () => {
      document.removeEventListener('mousedown', handlePointerDown);
      document.removeEventListener('keydown', handleEscape);
    };
  }, [isOpen, onDismiss, ref]);
};
