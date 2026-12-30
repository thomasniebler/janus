import React, { useEffect, useRef } from 'react';
import { AudioLines, Clock, CornerDownRight, Mic, Paperclip, Pencil, RefreshCw, Send, Square, X } from 'lucide-react';

import { MAX_QUEUED_MESSAGES, type DraftAttachment, type QueuedMessage } from '../../contexts/chatSession';
import type { Dictation } from '../../hooks/useDictation';
import { ATTACHMENT_ACCEPT } from '../../lib/chatAttachments';
import { Button } from '../ui/Button';
import { DraftAttachmentList } from './ChatAttachments';

/** The textarea grows with its text up to about eight lines, then scrolls. */
const MAX_INPUT_HEIGHT_PX = 200;

const ICON_BUTTON =
  'flex h-10 w-10 flex-shrink-0 items-center justify-center rounded-xl border border-gray-200 text-gray-500 transition-colors hover:bg-gray-100 disabled:cursor-not-allowed disabled:opacity-40 dark:border-gray-700 dark:text-gray-400 dark:hover:bg-gray-800';

/** A button inside the text field. */
const FIELD_BUTTON =
  'flex h-10 w-9 flex-shrink-0 items-center justify-center rounded-xl text-gray-500 transition-colors hover:text-primary focus:outline-none focus-visible:ring-2 focus-visible:ring-primary/50 dark:text-gray-400';

interface QueuedMessageListProps {
  items: QueuedMessage[];
  isBusy: boolean;
  onRemove: (id: string) => void;
  onEdit: (id: string) => void;
  onSendNow: (id: string) => void;
}

const QUEUE_NOTES: Record<QueuedMessage['status'], string> = {
  queued: 'Queued: sent when the current reply ends',
  steering: 'Adding to the current reply…',
  sent: 'Sent: runs when the current reply ends',
};

/** "2 files", or null without any. */
const filesLabel = ({ attachments, fileCount }: QueuedMessage): string | null => {
  const count = attachments?.length ?? fileCount ?? 0;
  return count === 0 ? null : `${count} ${count === 1 ? 'file' : 'files'}`;
};

/** Messages waiting for the running reply, with what the user can still do to each. */
const QueuedMessageList: React.FC<QueuedMessageListProps> = ({ items, isBusy, onRemove, onEdit, onSendNow }) => {
  if (items.length === 0) return null;
  return (
    <ul aria-label="Queued messages" className="space-y-1.5">
      {items.map((item) => {
        const waiting = item.status === 'queued';
        const files = filesLabel(item);
        const name = item.text || files;
        return (
          <li
            key={item.id}
            className="flex items-start gap-2 rounded-xl border border-dashed border-gray-300 bg-white/70 px-2.5 py-1.5 text-sm dark:border-gray-600 dark:bg-gray-900/50"
          >
            <Clock size={14} className="mt-0.5 flex-shrink-0 text-gray-400" aria-hidden="true" />
            <div className="min-w-0 flex-1">
              <p className="line-clamp-2 whitespace-pre-wrap break-words text-gray-700 dark:text-gray-200">{name}</p>
              <p className="text-[11px] text-gray-500 dark:text-gray-400">
                {QUEUE_NOTES[item.status]}
                {files && item.text && ` · ${files}`}
              </p>
            </div>
            {waiting && (
              <div className="flex flex-shrink-0 items-center gap-0.5">
                {/* A running reply takes text only. */}
                {isBusy && !item.attachments && (
                  <button
                    type="button"
                    onClick={() => onSendNow(item.id)}
                    className="flex items-center gap-1 rounded-md px-1.5 py-1 text-[11px] font-semibold text-primary hover:bg-primary/10"
                    title="Add this to the reply Janus is working on now"
                  >
                    <CornerDownRight size={12} aria-hidden="true" />
                    Send now
                  </button>
                )}
                {!item.isAnswer && (
                  <>
                    <button
                      type="button"
                      onClick={() => onEdit(item.id)}
                      aria-label={`Edit queued message: ${name}`}
                      className="rounded-md p-1 text-gray-500 hover:bg-gray-100 dark:hover:bg-gray-800"
                    >
                      <Pencil size={13} />
                    </button>
                    <button
                      type="button"
                      onClick={() => onRemove(item.id)}
                      aria-label={`Remove queued message: ${name}`}
                      className="rounded-md p-1 text-gray-500 hover:bg-gray-100 dark:hover:bg-gray-800"
                    >
                      <X size={13} />
                    </button>
                  </>
                )}
              </div>
            )}
          </li>
        );
      })}
    </ul>
  );
};

export interface ChatComposerViewProps {
  draft: string;
  onDraftChange: (value: string) => void;
  /** Files picked for this message. */
  files: DraftAttachment[];
  onAddFiles: (files: File[]) => void;
  onRemoveFile: (key: string) => void;
  onSend: () => void;
  isBusy: boolean;
  isStopping: boolean;
  onStop: () => void;
  /** What Janus is doing right now; `null` while idle. */
  activity: string | null;
  queued: QueuedMessage[];
  onRemoveQueued: (id: string) => void;
  onEditQueued: (id: string) => void;
  onSendQueuedNow: (id: string) => void;
  dictation: Pick<Dictation, 'supported' | 'listening' | 'interim' | 'error' | 'toggle'>;
  /** Starts talk mode; omitted when this browser cannot listen and speak. */
  onStartTalk?: () => void;
}

const DictationButton: React.FC<{ dictation: ChatComposerViewProps['dictation'] }> = ({ dictation }) => {
  if (!dictation.supported) return null;
  const label = dictation.listening ? 'Stop dictation' : 'Dictate';
  return (
    <button
      type="button"
      onClick={dictation.toggle}
      aria-pressed={dictation.listening}
      aria-label={label}
      title={dictation.listening ? label : 'Dictate into the message'}
      className={`${FIELD_BUTTON} ${dictation.listening ? 'text-red-600 dark:text-red-300' : ''}`}
    >
      <Mic size={18} className={dictation.listening ? 'animate-pulse' : ''} />
    </button>
  );
};

/** Picks images and documents; on a phone the system also offers the camera. */
const AttachButton: React.FC<{ onAddFiles: (files: File[]) => void }> = ({ onAddFiles }) => {
  const pickerRef = useRef<HTMLInputElement>(null);
  return (
    <>
      <input
        ref={pickerRef}
        type="file"
        multiple
        hidden
        accept={ATTACHMENT_ACCEPT}
        aria-label="Images or documents"
        onChange={(event) => {
          onAddFiles(Array.from(event.target.files ?? []));
          event.target.value = ''; // so the same file can be picked again
        }}
      />
      <button type="button" onClick={() => pickerRef.current?.click()} aria-label="Attach files" title="Attach images or documents" className={FIELD_BUTTON}>
        <Paperclip size={18} />
      </button>
    </>
  );
};

interface SendButtonsProps {
  isBusy: boolean;
  isStopping: boolean;
  canSend: boolean;
  onStop: () => void;
}

/** Stop while a reply runs, and Send, which queues while one runs. */
const SendButtons: React.FC<SendButtonsProps> = ({ isBusy, isStopping, canSend, onStop }) => (
  <>
    {isBusy && (
      <Button
        type="button"
        variant="outline"
        onClick={onStop}
        disabled={isStopping}
        aria-label="Stop reply"
        title="Stop the reply"
        icon={<Square size={16} fill="currentColor" />}
        className="h-10 max-sm:px-3"
      />
    )}
    <Button
      type="submit"
      disabled={!canSend}
      aria-label={isBusy ? 'Queue message' : 'Send message'}
      title={isBusy ? 'Queue: sent when the current reply ends' : 'Send'}
      icon={<Send size={18} />}
      className="h-10 max-sm:px-3"
    />
  </>
);

/**
 * The chat input. It never locks: while Janus works on a reply, a sent message queues
 * (and can be edited, removed, or sent into the running reply), Stop ends the reply, and
 * the line above the input says what Janus is doing. The text is 16px on touch screens, because iOS
 * zooms the page into a smaller field. Enter sends, Shift+Enter breaks. Files are picked with the
 * paper clip, pasted, or dropped on the input.
 */
export const ChatComposerView: React.FC<ChatComposerViewProps> = ({
  draft,
  onDraftChange,
  files,
  onAddFiles,
  onRemoveFile,
  onSend,
  isBusy,
  isStopping,
  onStop,
  activity,
  queued,
  onRemoveQueued,
  onEditQueued,
  onSendQueuedNow,
  dictation,
  onStartTalk,
}) => {
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const hasContent = Boolean(draft.trim()) || files.some((file) => file.status === 'ready');
  const isUploading = files.some((file) => file.status === 'uploading');
  const queueFull = queued.length >= MAX_QUEUED_MESSAGES;

  const canSend = hasContent && !isUploading && !queueFull;

  useEffect(() => {
    const input = inputRef.current;
    if (!input) return;
    input.style.height = 'auto';
    input.style.height = `${Math.min(input.scrollHeight, MAX_INPUT_HEIGHT_PX)}px`;
  }, [draft]);

  const submit = (event?: React.FormEvent) => {
    event?.preventDefault();
    if (!canSend) return;
    onSend();
  };

  const onKeyDown = (event: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) submit(event);
  };

  const onPaste = (event: React.ClipboardEvent) => {
    // Copied from a table or a document, the text comes with a picture of itself: then the text is meant.
    if (event.clipboardData.files.length === 0 || event.clipboardData.getData('text/plain')) return;
    event.preventDefault();
    onAddFiles(Array.from(event.clipboardData.files));
  };

  const onDrop = (event: React.DragEvent) => {
    if (event.dataTransfer.files.length === 0) return;
    event.preventDefault();
    onAddFiles(Array.from(event.dataTransfer.files));
  };

  const status = dictation.error ?? (queueFull ? `${MAX_QUEUED_MESSAGES} messages are waiting: remove one or wait for the reply.` : activity);

  return (
    <form
      onSubmit={submit}
      onDragOver={(event) => event.dataTransfer.types.includes('Files') && event.preventDefault()}
      onDrop={onDrop}
      aria-label="Message Janus"
      className="space-y-2 border-t border-gray-100 bg-gray-50/50 p-3 dark:border-gray-800 dark:bg-gray-800/50"
    >
      <QueuedMessageList items={queued} isBusy={isBusy} onRemove={onRemoveQueued} onEdit={onEditQueued} onSendNow={onSendQueuedNow} />
      <DraftAttachmentList files={files} onRemove={onRemoveFile} />
      {status && (
        <p role="status" aria-live="polite" className="flex items-center gap-1.5 text-xs text-gray-500 dark:text-gray-400">
          {isBusy && !dictation.error && <RefreshCw size={11} className="animate-spin" aria-hidden="true" />}
          {status}
        </p>
      )}
      <div className="flex items-end gap-2">
        {/* One field for the eye and for the focus ring: the text is bare, whatever the shell gives form fields. */}
        <div className="flex min-w-0 flex-1 items-end rounded-xl border border-gray-200 bg-white focus-within:ring-2 focus-within:ring-primary/50 dark:border-gray-700 dark:bg-dark-bg uiv2:border-v2-border uiv2:bg-[#070c11] uiv2:focus-within:ring-v2-accent/60 uiv3:border-v3-border uiv3:bg-[#100705] uiv3:focus-within:ring-v3-accent/60 uiv4:border-gray-300 uiv4:bg-[#fffdf8] uiv4:focus-within:ring-v4-ink">
          <AttachButton onAddFiles={onAddFiles} />
          <textarea
            ref={inputRef}
            rows={1}
            value={dictation.listening && dictation.interim ? `${draft}${draft ? ' ' : ''}${dictation.interim}` : draft}
            onChange={(event) => onDraftChange(event.target.value)}
            onKeyDown={onKeyDown}
            onPaste={onPaste}
            readOnly={dictation.listening}
            placeholder="Ask a question..."
            aria-label="Message"
            className="min-h-10 min-w-0 flex-1 resize-none border-0 bg-transparent! shadow-none! outline-none! px-1 py-2 text-sm leading-6 placeholder-shown:overflow-hidden placeholder-shown:whitespace-nowrap [@media(pointer:coarse)]:text-base"
          />
          <DictationButton dictation={dictation} />
        </div>
        {onStartTalk && (
          <button type="button" onClick={onStartTalk} aria-label="Talk to Janus" title="Talk to Janus" className={`${ICON_BUTTON} ${isBusy || hasContent ? 'max-sm:hidden' : ''}`}>
            <AudioLines size={18} />
          </button>
        )}
        <SendButtons isBusy={isBusy} isStopping={isStopping} canSend={canSend} onStop={onStop} />
      </div>
    </form>
  );
};
