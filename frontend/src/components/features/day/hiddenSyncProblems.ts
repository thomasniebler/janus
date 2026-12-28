import type { PlannerAccount } from '../../../types';

const STORAGE_KEY = 'janus.hiddenSyncProblems';

/**
 * Names one run of failures of a source. The last successful sync is part of it, so a problem
 * that was solved and comes back shows again.
 */
export const problemKey = (account: PlannerAccount) =>
  [account.id, account.last_sync_at ?? '', account.last_sync_error].join('|');

/** The problems this browser hid; none when storage is unavailable or broken. */
export function readHiddenProblems(): string[] {
  try {
    const stored: unknown = JSON.parse(window.localStorage.getItem(STORAGE_KEY) ?? '[]');
    return Array.isArray(stored) ? stored.filter((key) => typeof key === 'string') : [];
  } catch {
    return [];
  }
}

export function writeHiddenProblems(keys: string[]): void {
  try {
    window.localStorage.setItem(STORAGE_KEY, JSON.stringify(keys));
  } catch {
    // Without storage the problem stays hidden until the page is loaded again.
  }
}
