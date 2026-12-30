import { useCallback, useEffect, useMemo, useState } from 'react';

import { chatDraftFilesStorageKey, chatDraftStorageKey, type SendOptions } from './chatSession';
import { readStoredDraft, writeStoredDraft } from './chatStorage';
import { useDraftAttachments } from './useDraftAttachments';

/** The message being written: its text and its files, kept over a reload of the tab. */
export const useDraft = (scope: number | string) => {
  const draftKey = chatDraftStorageKey(scope);
  const [draft, setDraft] = useState(() => readStoredDraft(draftKey));
  const files = useDraftAttachments(chatDraftFilesStorageKey(scope));
  const { draftAttachments, addFiles, removeFile, clearFiles } = files;
  useEffect(() => writeStoredDraft(draftKey, draft), [draft, draftKey]);

  /** Sends the message with `send` and empties the composer; false when it cannot be sent (yet). */
  const sendDraft = useCallback(
    (send: (text: string, options?: SendOptions) => boolean) => {
      if (draftAttachments.some((item) => item.status === 'uploading')) return false;
      const attachments = draftAttachments.flatMap((item) => (item.status === 'ready' && item.file) || []);
      if (!send(draft, attachments.length > 0 ? { attachments } : undefined)) return false;
      setDraft('');
      clearFiles();
      return true;
    },
    [clearFiles, draft, draftAttachments]
  );

  /** The part of the session value the draft provides to chat views. */
  const api = useMemo(
    () => ({ draft, setDraft, draftAttachments, addFiles, removeFile }),
    [addFiles, draft, draftAttachments, removeFile]
  );

  return { api, setDraft, sendDraft, restoreFiles: files.restoreFiles };
};
