import { useCallback, useEffect, useMemo, useRef, useState } from 'react';

import { chatAttachmentApi, MAX_ATTACHMENTS, prepareAttachment, type ChatAttachment } from '../lib/chatAttachments';
import { requestErrorMessage } from '../lib/requestErrors';
import type { DraftAttachment } from './chatSession';
import { readStoredFiles, writeStoredFiles } from './chatStorage';

let sequence = 0;
const newKey = () => `file-${(sequence += 1)}`;

const ready = (file: ChatAttachment): DraftAttachment => ({ key: file.id, name: file.name, status: 'ready', file });

const TOO_MANY = `A message takes ${MAX_ATTACHMENTS} files at most.`;

/** Uploaded files beyond the limit wait, marked, until there is room: a queued message may bring its own back. */
const capped = (items: DraftAttachment[]): DraftAttachment[] => {
  let count = 0;
  return items.map((item) => {
    if (!item.file) return item;
    count += 1;
    return count > MAX_ATTACHMENTS ? { ...item, status: 'error', error: TOO_MANY } : { ...item, status: 'ready', error: undefined };
  });
};

/**
 * The files the user picked for the message they are writing. Each is uploaded at once, so sending
 * is instant and a reload of the tab (a phone does that after the camera) keeps them.
 */
export const useDraftAttachments = (storageKey: string) => {
  const [items, setItems] = useState<DraftAttachment[]>(() => capped(readStoredFiles(storageKey).map(ready)));
  // The source of truth, updated synchronously, so an upload that ends sees a removal in the same tick.
  const itemsRef = useRef(items);
  const update = useCallback((change: (current: DraftAttachment[]) => DraftAttachment[]) => {
    itemsRef.current = capped(change(itemsRef.current));
    setItems(itemsRef.current);
  }, []);

  useEffect(() => writeStoredFiles(storageKey, items.flatMap((item) => item.file ?? [])), [items, storageKey]);

  const upload = useCallback(
    async (key: string, original: File) => {
      const settle = (result: Partial<DraftAttachment>) =>
        update((current) => current.map((item) => (item.key === key ? { ...item, ...result } : item)));
      try {
        const file = (await chatAttachmentApi.upload(await prepareAttachment(original))).data;
        if (itemsRef.current.some((item) => item.key === key)) settle({ status: 'ready', name: file.name, file });
        else void chatAttachmentApi.remove(file.id).catch(() => {}); // taken out while it uploaded
      } catch (error) {
        settle({ status: 'error', error: requestErrorMessage(error, 'The upload failed.') });
      }
    },
    [update]
  );

  const addFiles = useCallback(
    (files: File[]) => {
      const free = MAX_ATTACHMENTS - itemsRef.current.filter((item) => item.status !== 'error').length;
      const added = files.map((file, index) => ({ file, key: newKey(), fits: index < free }));
      update((current) => [
        ...current,
        ...added.map(({ file, key, fits }): DraftAttachment =>
          fits
            ? { key, name: file.name, status: 'uploading' }
            : { key, name: file.name, status: 'error', error: TOO_MANY }
        ),
      ]);
      added.filter(({ fits }) => fits).forEach(({ file, key }) => void upload(key, file));
    },
    [update, upload]
  );

  const removeFile = useCallback(
    (key: string) => {
      const file = itemsRef.current.find((item) => item.key === key)?.file;
      update((current) => current.filter((item) => item.key !== key));
      // Left behind, it goes by itself after a day.
      if (file) void chatAttachmentApi.remove(file.id).catch(() => {});
    },
    [update]
  );

  /** Puts the files of a queued message back, in front of what was picked since. */
  const restoreFiles = useCallback((files: ChatAttachment[]) => update((current) => [...files.map(ready), ...current]), [update]);
  /** The uploaded files went with a message; one that failed or did not fit stays, so nobody thinks it was sent. */
  const clearFiles = useCallback(() => update((current) => current.filter((item) => item.status === 'error')), [update]);

  return useMemo(
    () => ({ draftAttachments: items, addFiles, removeFile, restoreFiles, clearFiles }),
    [addFiles, clearFiles, items, removeFile, restoreFiles]
  );
};
