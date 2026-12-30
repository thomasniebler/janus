import { act, renderHook, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import { chatAttachmentApi, MAX_ATTACHMENTS, type ChatAttachment } from '../lib/chatAttachments';
import { useDraft } from './useDraft';

const stored = (id: string): ChatAttachment => ({ id, kind: 'document', name: `${id}.txt`, mime_type: 'text/plain', size_bytes: 1 });
const picked = (name = 'a.txt') => new File(['x'], name, { type: 'text/plain' });
type Uploaded = Awaited<ReturnType<typeof chatAttachmentApi.upload>>;

describe('useDraft', () => {
  const upload = vi.spyOn(chatAttachmentApi, 'upload');
  const remove = vi.spyOn(chatAttachmentApi, 'remove');
  beforeEach(() => {
    window.sessionStorage.clear();
    upload.mockReset();
    remove.mockReset().mockResolvedValue({} as Awaited<ReturnType<typeof chatAttachmentApi.remove>>);
  });

  it('sends the files once they are uploaded, not before', async () => {
    let finish!: (value: Uploaded) => void;
    upload.mockReturnValue(new Promise<Uploaded>((resolve) => (finish = resolve)));
    const { result } = renderHook(() => useDraft('u1'));
    const send = vi.fn(() => true);

    act(() => result.current.api.addFiles([picked()]));
    expect(result.current.sendDraft(send)).toBe(false);
    expect(send).not.toHaveBeenCalled();

    await waitFor(() => expect(upload).toHaveBeenCalled());
    await act(async () => finish({ data: stored('a') } as Uploaded));
    act(() => expect(result.current.sendDraft(send)).toBe(true));
    expect(send).toHaveBeenCalledWith('', { attachments: [stored('a')] });
    expect(result.current.api.draftAttachments).toEqual([]);
  });

  it('keeps what does not fit when a queued message brings its files back', () => {
    const { result } = renderHook(() => useDraft('u1'));
    const ids = Array.from({ length: MAX_ATTACHMENTS }, (_, index) => `new-${index}`);
    act(() => result.current.restoreFiles(ids.map(stored)));
    act(() => result.current.restoreFiles([stored('queued')]));
    const send = vi.fn(() => true);

    act(() => void result.current.sendDraft(send));
    const sent = ['queued', ...ids.slice(0, -1)].map(stored);
    expect(send).toHaveBeenCalledWith('', { attachments: sent });
    // The last one was not sent: it stays, ready for the next message.
    expect(result.current.api.draftAttachments).toEqual([expect.objectContaining({ status: 'ready', file: stored(ids.at(-1)!) })]);
  });

  it('keeps text and files over a reload of the tab', async () => {
    upload.mockResolvedValue({ data: stored('a') } as Uploaded);
    const first = renderHook(() => useDraft('u1'));
    act(() => first.result.current.setDraft('Look'));
    act(() => first.result.current.api.addFiles([picked()]));
    await waitFor(() => expect(first.result.current.api.draftAttachments[0].status).toBe('ready'));
    first.unmount();

    const { result } = renderHook(() => useDraft('u1'));
    expect(result.current.api.draft).toBe('Look');
    expect(result.current.api.draftAttachments.map((item) => item.file)).toEqual([stored('a')]);
    expect(renderHook(() => useDraft('u2')).result.current.api.draftAttachments).toEqual([]);
  });

  it('says why a file failed and leaves it there when the rest is sent', async () => {
    upload.mockRejectedValueOnce(new Error('offline')).mockResolvedValue({ data: stored('b') } as Uploaded);
    const { result } = renderHook(() => useDraft('u1'));
    act(() => result.current.api.addFiles([picked('bad.txt'), picked('b.txt')]));
    await waitFor(() => expect(result.current.api.draftAttachments.map((item) => item.status).sort()).toEqual(['error', 'ready']));
    act(() => void result.current.sendDraft(() => true));
    expect(result.current.api.draftAttachments).toHaveLength(1);
    expect(result.current.api.draftAttachments[0].error).toBe('The upload failed.');
  });

  it('takes back a removed file on the server, also one that was still uploading', async () => {
    let finish!: (value: Uploaded) => void;
    upload.mockReturnValueOnce(new Promise<Uploaded>((resolve) => (finish = resolve)));
    const { result } = renderHook(() => useDraft('u1'));
    act(() => result.current.api.addFiles([picked()]));
    await waitFor(() => expect(upload).toHaveBeenCalled());
    act(() => result.current.api.removeFile(result.current.api.draftAttachments[0].key));
    await act(async () => finish({ data: stored('late') } as Uploaded));
    expect(remove).toHaveBeenCalledWith('late');

    act(() => result.current.restoreFiles([stored('queued')]));
    act(() => result.current.api.removeFile('queued'));
    expect(remove).toHaveBeenLastCalledWith('queued');
    expect(result.current.api.draftAttachments).toEqual([]);
  });

  it('uploads no more files than a message takes', async () => {
    upload.mockImplementation(async (file) => ({ data: stored(file.name) }) as Uploaded);
    const { result } = renderHook(() => useDraft('u1'));
    act(() => result.current.api.addFiles(Array.from({ length: MAX_ATTACHMENTS + 1 }, (_, index) => picked(`${index}`))));
    await waitFor(() => expect(upload).toHaveBeenCalledTimes(MAX_ATTACHMENTS));
    expect(result.current.api.draftAttachments.at(-1)).toMatchObject({ status: 'error', error: 'A message takes 6 files at most.' });
  });
});
