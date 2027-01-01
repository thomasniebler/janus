import React from 'react';
import { ChevronDown, type LucideIcon } from 'lucide-react';
import { PHONE_MEDIA_QUERY, useMediaQuery } from '../../hooks/useMediaQuery';
import { NavBadge } from './NavBadge';

export interface PageSectionNavItem {
  id: string;
  name: string;
  icon: LucideIcon;
  tabId?: string;
  panelId?: string;
  /** Count shown next to the entry, e.g. peer questions on Tools & Safety. */
  badge?: number;
  badgeLabel?: string;
}

export interface PageSectionNavSection {
  title?: string;
  items: PageSectionNavItem[];
}

interface PageSectionNavProps {
  sections: PageSectionNavSection[];
  activeId: string;
  onSelect: (id: string) => void;
  ariaLabel: string;
  /** `rail` stacks the entries vertically for a sidebar; `bar` (default) runs them on in one or two slim rows, folded into one button on a phone. */
  variant?: 'bar' | 'rail';
}

export const PageSectionNav: React.FC<PageSectionNavProps> = ({ sections, activeId, onSelect, ariaLabel, variant = 'bar' }) => {
  const isRail = variant === 'rail';
  const items = React.useMemo(() => sections.flatMap((section) => section.items), [sections]);
  const isPhone = useMediaQuery(PHONE_MEDIA_QUERY);
  const isFoldable = !isRail && isPhone;
  const [isOpen, setIsOpen] = React.useState(false);
  const listId = React.useId();
  const active = items.find((item) => item.id === activeId);
  // What waits behind the closed button, so a badge on another page is not lost.
  const waiting = items.reduce((sum, item) => sum + (item.badge ?? 0), 0);
  const itemRefs = React.useRef<Record<string, HTMLButtonElement | null>>({});

  const moveFocus = (nextIndex: number) => {
    const nextItem = items[nextIndex];
    if (!nextItem) {
      return;
    }
    onSelect(nextItem.id);
    itemRefs.current[nextItem.id]?.focus();
  };

  const handleKeyDown = (event: React.KeyboardEvent<HTMLButtonElement>, itemId: string) => {
    const currentIndex = items.findIndex((item) => item.id === itemId);
    if (currentIndex === -1) {
      return;
    }

    if (event.key === 'ArrowRight' || event.key === 'ArrowDown') {
      event.preventDefault();
      moveFocus((currentIndex + 1) % items.length);
      return;
    }

    if (event.key === 'ArrowLeft' || event.key === 'ArrowUp') {
      event.preventDefault();
      moveFocus((currentIndex - 1 + items.length) % items.length);
      return;
    }

    if (event.key === 'Home') {
      event.preventDefault();
      moveFocus(0);
      return;
    }

    if (event.key === 'End') {
      event.preventDefault();
      moveFocus(items.length - 1);
    }
  };

  const list = (
    <nav
      id={listId}
      hidden={isFoldable && !isOpen}
      className={
        isFoldable
          ? 'grid grid-cols-2 gap-1 rounded-xl border border-gray-200/80 bg-white/80 p-2 shadow-sm dark:border-gray-800 dark:bg-dark-card/80 uiv2:rounded-none uiv2:border-v2-border-bright uiv2:bg-v2-surface uiv3:rounded-md uiv3:border-v3-border uiv3:bg-v3-surface uiv4:rounded-3xl'
          : isRail
            ? undefined
            : 'flex flex-wrap gap-1'
      }
      aria-label={ariaLabel}
      aria-orientation={isRail ? 'vertical' : undefined}
      role="tablist"
    >
      {sections.map((section, sectionIndex) => (
        <div
          key={section.title ?? `section-${sectionIndex}`}
          // Only the sidebar has room for group titles: elsewhere they would give every group a row of its own.
          className={!isRail ? 'contents' : sectionIndex > 0 ? 'mt-2 border-t border-gray-200 pt-2 dark:border-gray-800' : undefined}
        >
          {isRail && section.title && (
            <div className="mb-1 px-1">
              <span className="text-[10px] font-bold uppercase tracking-widest text-gray-400 dark:text-gray-500">
                {section.title}
              </span>
            </div>
          )}

          <div className={isRail ? 'flex flex-col gap-1' : 'contents'}>
            {section.items.map((item) => (
              <button
                key={item.id}
                type="button"
                ref={(node) => {
                  itemRefs.current[item.id] = node;
                }}
                onClick={() => {
                  onSelect(item.id);
                  setIsOpen(false);
                }}
                onKeyDown={(event) => handleKeyDown(event, item.id)}
                id={item.tabId}
                role="tab"
                aria-selected={activeId === item.id}
                aria-controls={item.panelId}
                tabIndex={activeId === item.id ? 0 : -1}
                className={`${isRail ? 'flex w-full gap-2 px-3 py-2 text-sm' : isFoldable ? 'flex min-h-11 min-w-0 gap-2 px-2.5 text-left text-sm' : 'inline-flex gap-1.5 px-2.5 py-1.5 text-[13px]'} items-center rounded-xl font-bold transition-colors uiv2:rounded-none uiv3:rounded-none uiv4:rounded-full uiv2:font-terminal uiv2:text-[11px] uiv2:uppercase uiv2:tracking-[0.14em] uiv3:font-typewriter uiv3:text-[11px] uiv3:uppercase uiv3:tracking-[0.12em] ${
                  activeId === item.id
                    ? 'bg-primary text-white uiv5:bg-v5-raised uiv5:text-v5-accent uiv2:bg-v2-accent uiv2:text-v2-bg uiv2:shadow-[0_0_14px_0_rgba(198,242,74,0.4)] uiv3:border uiv3:border-v3-accent uiv3:bg-v3-accent uiv3:text-[#1a0b07] uiv3:shadow-none'
                    : 'text-gray-500 dark:text-gray-400 hover:bg-gray-100 dark:hover:bg-gray-800 uiv2:border uiv2:border-v2-border uiv2:text-v2-text-muted uiv2:hover:border-v2-accent uiv2:hover:bg-v2-accent-soft uiv2:hover:text-v2-accent uiv3:border uiv3:border-v3-border uiv3:text-v3-text-muted uiv3:hover:border-v3-accent uiv3:hover:bg-v3-accent-soft uiv3:hover:text-v3-accent-bright'
                }`}
              >
                <item.icon size={isRail || isFoldable ? 18 : 15} className="shrink-0" aria-hidden="true" />
                {item.name}
                <NavBadge count={item.badge} label={item.badgeLabel ?? ''} />
              </button>
            ))}
          </div>
        </div>
      ))}
    </nav>
  );
  if (!isFoldable) return list;
  const ActiveIcon = active?.icon;
  return (
    <div className="space-y-2">
      <button
        type="button"
        aria-expanded={isOpen}
        aria-controls={listId}
        onClick={() => setIsOpen((open) => !open)}
        className="flex min-h-11 w-full items-center gap-2 rounded-xl border border-gray-200 bg-white/80 px-3 text-sm font-bold dark:border-gray-800 dark:bg-dark-card/80 uiv2:rounded-none uiv2:border-v2-border-bright uiv2:bg-v2-surface uiv2:font-terminal uiv3:rounded-md uiv3:border-v3-border uiv3:bg-v3-surface uiv3:font-typewriter uiv4:rounded-full uiv4:border-0 uiv4:bg-v4-surface uiv4:px-4"
      >
        {ActiveIcon && <ActiveIcon size={18} aria-hidden="true" className="text-primary uiv2:text-v2-accent uiv3:text-v3-accent-bright" />}
        <span className="sr-only">{ariaLabel}:</span> {active?.name}
        {!isOpen && <NavBadge count={waiting} label={`${waiting} waiting`} />}
        <ChevronDown size={18} aria-hidden="true" className={`ml-auto transition-transform ${isOpen ? 'rotate-180' : ''}`} />
      </button>
      {list}
    </div>
  );
};
