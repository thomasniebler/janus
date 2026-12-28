import React, { useCallback, useId, useLayoutEffect, useRef, useState } from 'react';
import { CircleHelp } from 'lucide-react';

import { useDismiss } from '../../hooks/useDismiss';

/** Browsers without the popover API get a plain fixed box; with the attribute they would hide it. */
const POPOVER = 'popover' in HTMLElement.prototype ? 'manual' : undefined;

const GAP = 6;
const MARGIN = 12;

const POPUP_CLASS = [
  // The popup sits next to the label it explains, so it resets the type styles it would inherit from it.
  'fixed inset-auto z-50 m-0 max-h-[60dvh] w-80 max-w-[calc(100vw-1.5rem)] overflow-y-auto rounded-xl border border-gray-200 bg-white p-3 text-left font-sans text-sm font-normal normal-case leading-relaxed tracking-normal text-gray-700 shadow-2xl dark:border-gray-700 dark:bg-gray-900 dark:text-gray-200',
  '[&_a]:underline [&_ol]:list-decimal [&_ol]:space-y-1 [&_ol]:pl-5 [&_p+p]:mt-2 [&_p+ol]:mt-2',
  'uiv2:rounded-none uiv2:border-v2-border-bright uiv2:bg-v2-bg uiv2:text-v2-text uiv3:rounded-md uiv3:border-v3-border-bright uiv3:bg-v3-bg uiv3:text-v3-text uiv4:rounded-[22px] uiv4:border-v4-bg uiv4:bg-[#fffaf0] uiv4:text-v4-ink',
].join(' ');

/** Puts the popup under the button, or above it where there is more room, always inside the viewport. */
const place = (button: HTMLElement, popup: HTMLElement) => {
  const anchor = button.getBoundingClientRect();
  const { width, height } = popup.getBoundingClientRect();
  const maxLeft = window.innerWidth - width - MARGIN;
  const left = Math.max(MARGIN, Math.min(anchor.left + anchor.width / 2 - width / 2, maxLeft));
  const roomBelow = window.innerHeight - anchor.bottom - GAP - MARGIN;
  const isAbove = height > roomBelow && anchor.top > window.innerHeight - anchor.bottom;
  const wantedTop = isAbove ? anchor.top - GAP - height : anchor.bottom + GAP;
  // A low screen may have no room on either side; then the popup covers the button instead of leaving the screen.
  const top = Math.max(MARGIN, Math.min(wantedTop, window.innerHeight - height - MARGIN));
  popup.style.left = `${left}px`;
  popup.style.top = `${top}px`;
};

interface HelpTipProps {
  /** What the help is about; names the button for screen readers. */
  label: string;
  /** One to three short sentences. Warnings, errors and states belong on the page, not in here. */
  children: React.ReactNode;
}

/**
 * A question mark that opens a short explanation. The popup is in the browser's top layer, so no card or
 * dialog clips it. Place it beside a heading or label, not inside, or its name becomes part of theirs.
 */
export const HelpTip: React.FC<HelpTipProps> = ({ label, children }) => {
  const [isOpen, setIsOpen] = useState(false);
  const rootRef = useRef<HTMLSpanElement>(null);
  const buttonRef = useRef<HTMLButtonElement>(null);
  const popupRef = useRef<HTMLDivElement>(null);
  const popupId = useId();
  const buttonId = useId();
  useDismiss(rootRef, isOpen, useCallback(() => setIsOpen(false), []));

  useLayoutEffect(() => {
    const button = buttonRef.current;
    const popup = popupRef.current;
    if (!isOpen || !button || !popup) return undefined;
    popup.showPopover?.();
    const update = () => place(button, popup);
    update();
    window.addEventListener('scroll', update, true);
    window.addEventListener('resize', update);
    return () => {
      window.removeEventListener('scroll', update, true);
      window.removeEventListener('resize', update);
    };
  }, [isOpen]);

  const closeOnEscape = (event: React.KeyboardEvent) => {
    if (event.key !== 'Escape' || !isOpen) return;
    // Only the popup closes, not the dialog around it.
    event.stopPropagation();
    setIsOpen(false);
    buttonRef.current?.focus();
  };

  return (
    <span ref={rootRef} className="inline-flex shrink-0" onKeyDown={closeOnEscape}>
      <button
        ref={buttonRef}
        type="button"
        id={buttonId}
        aria-expanded={isOpen}
        aria-controls={isOpen ? popupId : undefined}
        onClick={() => setIsOpen((open) => !open)}
        className="-my-2 inline-flex h-9 w-9 items-center justify-center rounded-full text-gray-400 transition-colors hover:text-primary aria-expanded:text-primary uiv2:hover:text-v2-accent uiv2:aria-expanded:text-v2-accent uiv3:hover:text-v3-accent-bright uiv3:aria-expanded:text-v3-accent-bright uiv4:text-v4-ink-muted uiv4:hover:text-v4-ink uiv4:aria-expanded:text-v4-ink"
      >
        <CircleHelp size={16} aria-hidden="true" />
        {/* Text instead of aria-label, so looking a field up by its label finds only the field. */}
        <span className="sr-only">Help: {label}</span>
      </button>
      {isOpen && (
        <div ref={popupRef} id={popupId} popover={POPOVER} role="region" aria-labelledby={buttonId} className={POPUP_CLASS}>
          {children}
        </div>
      )}
    </span>
  );
};
