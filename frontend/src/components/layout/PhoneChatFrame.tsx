import React, { useEffect, useRef } from 'react';

/** Keeps an element on the part of the screen that is visible: iOS lays the keyboard over the page without resizing it. */
const useVisibleArea = <T extends HTMLElement>() => {
  const ref = useRef<T>(null);
  useEffect(() => {
    const viewport = window.visualViewport;
    if (!viewport) return;
    const fit = () => {
      // Zoomed in, the visible part is a detail of the page, not its frame.
      if (!ref.current || viewport.scale > 1.01) return;
      ref.current.style.top = `${viewport.offsetTop}px`;
      ref.current.style.height = `${viewport.height}px`;
    };
    fit();
    viewport.addEventListener('resize', fit);
    viewport.addEventListener('scroll', fit);
    return () => {
      viewport.removeEventListener('resize', fit);
      viewport.removeEventListener('scroll', fit);
    };
  }, []);
  return ref;
};

/**
 * Stands in for every shell on a phone's chat page: the chat takes the whole screen, and the
 * navigation is behind the menu button in its head (`PhoneMenu`).
 */
export const PhoneChatFrame: React.FC<{ children: React.ReactNode }> = ({ children }) => (
  <main
    ref={useVisibleArea<HTMLElement>()}
    data-testid="phone-chat"
    className="fixed inset-x-0 top-0 flex h-dvh flex-col overflow-hidden bg-[#071330] font-sans text-[#e8f0ff] uiv2:bg-v2-bg uiv2:text-v2-text uiv3:bg-v3-bg uiv3:font-typewriter uiv3:text-v3-text uiv4:bg-v4-bg uiv4:font-owl uiv4:text-v4-ink uiv5:bg-v5-bg uiv5:font-plain uiv5:text-v5-text"
  >
    {children}
  </main>
);
