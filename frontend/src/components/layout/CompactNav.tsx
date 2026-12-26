import React from 'react';
import { Link } from 'react-router-dom';

import { NavBadge } from './NavBadge';
import { isNavItemActive, type NavItem } from './useNavItems';

interface CompactNavProps {
  items: NavItem[];
  pathname: string;
}

/**
 * The classic shell's primary navigation below `lg`, where the sidebar is hidden: one row under the
 * header with every page as an icon and a short name, so nothing has to be scrolled into view on a phone.
 */
export const CompactNav: React.FC<CompactNavProps> = ({ items, pathname }) => (
  <nav
    aria-label="Primary (compact)"
    className="flex h-14 items-stretch border-t px-1 sm:px-4 lg:hidden"
    style={{ borderTopColor: 'rgba(99, 160, 255, 0.14)' }}
  >
    {items.map((item) => {
      const isActive = isNavItemActive(item, pathname);
      return (
        <Link
          key={item.path}
          to={item.path}
          title={item.name}
          aria-current={isActive ? 'page' : undefined}
          className="relative flex min-w-0 flex-1 flex-col items-center justify-center gap-1 rounded-[6px] text-[10px] font-medium leading-none transition-colors sm:text-xs"
          style={{
            background: isActive ? 'rgba(59, 130, 246, 0.18)' : undefined,
            color: isActive ? '#93c5fd' : 'rgba(180, 210, 255, 0.75)',
          }}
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
