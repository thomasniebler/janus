import React, { useState } from 'react';
import { LogOut, MoreHorizontal } from 'lucide-react';
import { Link } from 'react-router-dom';

import { NavBadge } from '../layout/NavBadge';
import { SearchButton } from '../layout/SearchButton';
import { isNavItemActive, type NavItem } from '../layout/useNavItems';
import type { User } from '../../types';

/** The short word under a main entry's icon; the other entries follow as icons, or under "More". */
const MAIN_LABELS: Record<string, string> = {
  '/chat': 'Chat',
  '/day': 'Day',
  '/memory': 'Nest',
};
const MAIN_ORDER = Object.keys(MAIN_LABELS);

interface AppNavV4Props {
  items: NavItem[];
  pathname: string;
  currentUser: User;
  /** Wide screens show every entry; narrow ones fold the rest into "More". */
  isWide: boolean;
  onLogout: () => void;
}

const slotClass = (isActive: boolean) =>
  `relative flex h-14 min-w-0 flex-1 flex-col items-center justify-center gap-px rounded-full px-1 text-[13px] font-medium ${
    isActive ? 'bg-v4-yellow text-v4-ink' : 'text-v4-sheet hover:bg-v4-plum'
  }`;

const MainLink: React.FC<{ item: NavItem; isActive: boolean }> = ({ item, isActive }) => (
  <Link to={item.path} aria-current={isActive ? 'page' : undefined} title={item.name} className={slotClass(isActive)}>
    <item.icon size={22} aria-hidden="true" />
    {MAIN_LABELS[item.path]}
    {(item.badge ?? 0) > 0 && (
      <span className="absolute right-1 top-0.5">
        <NavBadge count={item.badge} label={item.badgeLabel ?? ''} />
      </span>
    )}
  </Link>
);

/** UIv4's navigation: a plum pill at the bottom of the screen. */
export const AppNavV4: React.FC<AppNavV4Props> = ({ items, pathname, currentUser, isWide, onLogout }) => {
  const [isMoreOpen, setIsMoreOpen] = useState(false);
  const main = MAIN_ORDER.flatMap((path) => items.filter((item) => item.path === path));
  const rest = items.filter((item) => !(item.path in MAIN_LABELS));
  const restBadge = rest.reduce((total, item) => total + (item.badge ?? 0), 0);
  const isRestActive = rest.some((item) => isNavItemActive(item, pathname));

  return (
    <nav
      aria-label="Primary"
      className={`relative flex h-16 items-center gap-0.5 rounded-full bg-v4-ink p-1 ${isWide ? 'shrink-0' : 'w-full'}`}
      onKeyDown={(event) => {
        if (event.key === 'Escape') setIsMoreOpen(false);
      }}
    >
      {main.map((item) => (
        <div key={item.path} className={isWide ? 'flex w-[4.6rem]' : 'flex min-w-0 flex-1'}>
          <MainLink item={item} isActive={isNavItemActive(item, pathname)} />
        </div>
      ))}

      {isWide ? (
        <>
          <span aria-hidden="true" className="mx-1.5 h-8 w-0.5 shrink-0 rounded-full bg-v4-feather" />
          {rest.map((item) => {
            const isActive = isNavItemActive(item, pathname);
            return (
              <Link
                key={item.path}
                to={item.path}
                aria-label={item.name}
                title={item.name}
                aria-current={isActive ? 'page' : undefined}
                className={`relative flex h-12 w-12 shrink-0 items-center justify-center rounded-full ${isActive ? 'bg-v4-yellow text-v4-ink' : 'text-v4-sheet hover:bg-v4-plum'}`}
              >
                <item.icon size={21} aria-hidden="true" />
                {(item.badge ?? 0) > 0 && (
                  <span className="absolute -right-0.5 -top-0.5">
                    <NavBadge count={item.badge} label={item.badgeLabel ?? ''} />
                  </span>
                )}
              </Link>
            );
          })}
          <SearchButton size={21} className="flex h-12 w-12 shrink-0 items-center justify-center rounded-full text-v4-sheet hover:bg-v4-plum" />
          <button
            type="button"
            onClick={onLogout}
            aria-label="Logout"
            title={`Logout ${currentUser.username}`}
            className="flex h-12 w-12 shrink-0 items-center justify-center rounded-full text-v4-sheet hover:bg-v4-plum"
          >
            <LogOut size={21} aria-hidden="true" />
          </button>
        </>
      ) : (
        <div className="flex min-w-0 flex-1">
          <button type="button" aria-expanded={isMoreOpen} aria-controls="v4-more" onClick={() => setIsMoreOpen((open) => !open)} className={slotClass(isRestActive || isMoreOpen)}>
            <MoreHorizontal size={22} aria-hidden="true" />
            More
            {!isMoreOpen && restBadge > 0 && (
              <span className="absolute right-1 top-0.5">
                <NavBadge count={restBadge} label={rest.map((item) => item.badgeLabel).filter(Boolean).join(', ')} />
              </span>
            )}
          </button>
          {isMoreOpen && (
            <div id="v4-more" className="absolute bottom-[4.6rem] right-0 w-64 space-y-1 rounded-[28px] bg-v4-ink p-2 text-v4-sheet">
              {rest.map((item) => (
                <Link
                  key={item.path}
                  to={item.path}
                  onClick={() => setIsMoreOpen(false)}
                  aria-current={isNavItemActive(item, pathname) ? 'page' : undefined}
                  className="flex min-h-12 items-center gap-3 rounded-full px-4 text-[17px] font-medium hover:bg-v4-plum aria-[current=page]:bg-v4-yellow aria-[current=page]:text-v4-ink"
                >
                  <item.icon size={20} aria-hidden="true" />
                  {item.name}
                  <NavBadge count={item.badge} label={item.badgeLabel ?? ''} />
                </Link>
              ))}
              <SearchButton withName className="flex min-h-12 w-full items-center gap-3 rounded-full px-4 text-left text-[17px] font-medium hover:bg-v4-plum" />
              <button type="button" onClick={onLogout} className="flex min-h-12 w-full items-center gap-3 rounded-full px-4 text-left text-[17px] font-medium hover:bg-v4-plum">
                <LogOut size={20} aria-hidden="true" />
                Logout
              </button>
            </div>
          )}
        </div>
      )}
    </nav>
  );
};
