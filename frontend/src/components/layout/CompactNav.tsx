import React from 'react';
import { Link } from 'react-router-dom';

import { NavBadge } from './NavBadge';
import { isNavItemActive, type NavItem } from './useNavItems';

const LOOKS = {
  v1: {
    row: 'border-[rgba(99,160,255,0.14)] lg:hidden',
    link: 'rounded-[6px] font-medium max-sm:tracking-tighter sm:text-xs',
    active: 'bg-[rgba(59,130,246,0.18)] text-[#93c5fd]',
    idle: 'text-[rgba(180,210,255,0.75)]',
  },
  v2: {
    row: 'border-v2-border md:hidden',
    link: 'font-terminal font-bold max-sm:text-[9px] max-sm:tracking-tighter',
    active: 'bg-v2-accent-soft text-v2-accent',
    idle: 'text-v2-text-muted',
  },
  v3: {
    row: 'border-v3-border md:hidden',
    link: 'font-typewriter font-bold max-sm:text-[9px] max-sm:tracking-tighter',
    active: 'bg-v3-accent-soft text-v3-accent-bright',
    idle: 'text-v3-text-muted',
  },
} as const;

interface CompactNavProps {
  shell: keyof typeof LOOKS;
  items: NavItem[];
  pathname: string;
}

/**
 * The primary navigation of UIv1 to UIv3 on narrow screens: one row under the header with every page as
 * an icon and a short name, so no page and no number on it has to be scrolled into view on a phone.
 */
export const CompactNav: React.FC<CompactNavProps> = ({ shell, items, pathname }) => {
  const look = LOOKS[shell];
  return (
    <nav aria-label="Primary (compact)" className={`flex h-12 items-stretch md:h-14 border-t px-1 sm:px-4 ${look.row}`}>
      {items.map((item) => {
        const isActive = isNavItemActive(item, pathname);
        return (
          <Link
            key={item.path}
            to={item.path}
            title={item.name}
            aria-current={isActive ? 'page' : undefined}
            className={`relative flex min-w-0 flex-1 flex-col items-center justify-center gap-1 text-[10px] leading-none transition-colors ${look.link} ${isActive ? look.active : look.idle}`}
          >
            <item.icon size={19} aria-hidden="true" />
            <span aria-hidden="true">{item.shortName ?? item.name}</span>
            <span className="sr-only">{item.name}</span>
            <span className="absolute right-0 top-0.5">
              <NavBadge count={item.badge} label={item.badgeLabel ?? ''} />
            </span>
          </Link>
        );
      })}
    </nav>
  );
};
