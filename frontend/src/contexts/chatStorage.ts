/**
 * What the chat session keeps in sessionStorage for the tab: the active conversation
 * and the unsent draft. Storage can be missing or throw (private mode, blocked
 * storage); the session then simply does not survive a reload.
 */

export const readStoredConversationId = (key: string): number | null => {
  try {
    const raw = window.sessionStorage.getItem(key);
    if (raw == null) return null;
    const parsed = Number.parseInt(raw, 10);
    return Number.isFinite(parsed) && parsed > 0 ? parsed : null;
  } catch {
    return null;
  }
};

export const readStoredDraft = (key: string): string => {
  try {
    return window.sessionStorage.getItem(key) ?? '';
  } catch {
    return '';
  }
};

export const writeStoredDraft = (key: string, draft: string) => {
  try {
    if (draft) window.sessionStorage.setItem(key, draft);
    else window.sessionStorage.removeItem(key);
  } catch {
    // Ignore: the draft then only survives navigation.
  }
};

export const writeStoredConversationId = (key: string, conversationId: number | null) => {
  try {
    if (conversationId == null) {
      window.sessionStorage.removeItem(key);
    } else {
      window.sessionStorage.setItem(key, String(conversationId));
    }
  } catch {
    // Ignore: persistence is a convenience, not a requirement.
  }
};
