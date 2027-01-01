import React from 'react';
import { Search } from 'lucide-react';

import { openSearch } from '../features/search/openSearch';

interface SearchButtonProps {
  className?: string;
  size?: number;
  /** Shows the word beside the icon, for a row of a menu. */
  withName?: boolean;
}

/** Opens the search field; the keyboard way is Ctrl+K or Cmd+K. */
export const SearchButton: React.FC<SearchButtonProps> = ({ className, size = 20, withName = false }) => (
  <button type="button" onClick={openSearch} aria-label={withName ? undefined : 'Search'} title="Search (Ctrl+K)" className={className}>
    <Search size={size} aria-hidden="true" />
    {withName && 'Search'}
  </button>
);
