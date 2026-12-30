import { questionApi } from './questionApi';
import { parseServerDate } from './serverTime';

/**
 * One look at the main chat. What arrived after `since` and up to `until` (when the look began) is
 * new to the user; what arrives later comes in while they watch.
 */
export interface ChatVisit {
  chatId: number;
  /** When the user last looked before; null when they never did. */
  since: number | null;
  until: number;
}

/** Away for this long, a return to the tab counts as a new look. */
export const AWAY_MS = 2 * 60 * 1000;

let current: ChatVisit | null = null;
let hiddenAt: number | null = null;
/** When this tab last told the server that a chat was seen; the cached chat list can be older. */
const toldAt = new Map<number, number>();
const listeners = new Set<() => void>();

const emit = () => listeners.forEach((listener) => listener());

const tellSeen = (chatId: number) => {
  toldAt.set(chatId, Date.now());
  // Best effort: a marker that was not stored only shows a few seen messages as new again.
  void questionApi.read(chatId).catch(() => undefined);
};

const onVisibility = () => {
  if (!current) return;
  if (document.visibilityState === 'hidden') {
    hiddenAt = Date.now();
    tellSeen(current.chatId);
    return;
  }
  if (hiddenAt != null && Date.now() - hiddenAt >= AWAY_MS) {
    current = { chatId: current.chatId, since: hiddenAt, until: Date.now() };
    emit();
  }
  hiddenAt = null;
  tellSeen(current.chatId);
};

export const chatVisit = {
  subscribe: (listener: () => void) => {
    listeners.add(listener);
    if (listeners.size === 1) document.addEventListener('visibilitychange', onVisibility);
    return () => {
      listeners.delete(listener);
      if (listeners.size === 0) document.removeEventListener('visibilitychange', onVisibility);
    };
  },
  get: (): ChatVisit | null => current,
  /** The user looks at the main chat `chatId`, last seen at `seenAt` by the server's account. */
  begin: (chatId: number, seenAt: string | null | undefined) => {
    if (current?.chatId === chatId) return;
    const stored = parseServerDate(seenAt)?.getTime() ?? null;
    const told = toldAt.get(chatId) ?? null;
    current = { chatId, since: stored != null && told != null ? Math.max(stored, told) : (stored ?? told), until: Date.now() };
    hiddenAt = null;
    emit();
    tellSeen(chatId);
  },
  /** The user leaves the main chat: everything in it counts as seen. */
  end: (chatId: number) => {
    if (current?.chatId !== chatId) return;
    tellSeen(chatId);
    current = null;
    emit();
  },
  /** For tests: forget everything. */
  reset: () => {
    current = null;
    hiddenAt = null;
    toldAt.clear();
  },
};
