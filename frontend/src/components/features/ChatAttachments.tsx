import React from 'react';
import { FileText, Image, RefreshCw, X } from 'lucide-react';

import type { DraftAttachment } from '../../contexts/chatSession';
import { attachmentUrl, type ChatAttachment } from '../../lib/chatAttachments';

const THUMBNAIL = 'h-10 w-10 flex-shrink-0 rounded-lg object-cover';

const DraftIcon: React.FC<{ item: DraftAttachment }> = ({ item: { status, file } }) => {
  if (file?.kind === 'image') return <img src={attachmentUrl(file)} alt="" className={THUMBNAIL} />;
  const Icon = status === 'uploading' ? RefreshCw : FileText;
  return (
    <span className="flex h-10 w-6 flex-shrink-0 items-center justify-center text-gray-400">
      <Icon size={18} className={status === 'uploading' ? 'animate-spin' : ''} aria-hidden="true" />
    </span>
  );
};

interface DraftAttachmentListProps {
  files: DraftAttachment[];
  onRemove: (key: string) => void;
}

/** The files that go with the message being written, in one row that scrolls sideways, so it stays low. */
export const DraftAttachmentList: React.FC<DraftAttachmentListProps> = ({ files, onRemove }) => {
  if (files.length === 0) return null;
  return (
    <ul aria-label="Attached files" className="flex gap-1.5 overflow-x-auto">
      {files.map((item) => (
        <li
          key={item.key}
          className="flex max-w-60 flex-shrink-0 items-center gap-2 rounded-xl border border-gray-200 bg-white p-1 text-xs dark:border-gray-700 dark:bg-gray-900"
        >
          <DraftIcon item={item} />
          <div className="min-w-0">
            <p className="truncate font-medium">{item.name}</p>
            {item.status === 'uploading' && <p className="text-[11px] text-gray-500 dark:text-gray-400">Uploading…</p>}
            {item.error && (
              <p role="alert" className="line-clamp-2 text-[11px] text-red-600 dark:text-red-400" title={item.error}>
                {item.error}
              </p>
            )}
          </div>
          <button
            type="button"
            onClick={() => onRemove(item.key)}
            aria-label={`Remove ${item.name}`}
            className="flex h-8 w-7 flex-shrink-0 items-center justify-center rounded-lg text-gray-500 hover:bg-gray-100 dark:text-gray-400 dark:hover:bg-gray-800"
          >
            <X size={14} />
          </button>
        </li>
      ))}
    </ul>
  );
};

const FileLink: React.FC<{ file: ChatAttachment }> = ({ file }) => {
  const isImage = file.kind === 'image';
  const [isGone, setIsGone] = React.useState(false);
  if (isImage && !isGone) {
    return (
      <a href={attachmentUrl(file)} target="_blank" rel="noreferrer" title={file.name}>
        <img
          src={attachmentUrl(file)}
          alt={file.name}
          onError={() => setIsGone(true)}
          className="max-h-52 min-h-10 max-w-full rounded-xl object-contain uiv2:rounded-none"
        />
      </a>
    );
  }
  const Icon = isImage ? Image : FileText;
  return (
    <a
      href={attachmentUrl(file)}
      download={file.name}
      className="flex max-w-full items-center gap-2 rounded-xl border border-gray-200 bg-white px-2.5 py-1.5 text-xs font-medium hover:border-primary uiv2:rounded-none dark:border-gray-700 dark:bg-gray-900"
    >
      <Icon size={15} className="flex-shrink-0 text-gray-400" aria-hidden="true" />
      <span className="truncate">{file.name}</span>
    </a>
  );
};

/** The files of a message the user sent: images as pictures, documents as downloads. */
export const MessageAttachments: React.FC<{ attachments: ChatAttachment[] }> = ({ attachments }) => (
  <ul aria-label="Attached files" className="mb-1 flex max-w-full flex-wrap justify-end gap-1.5">
    {attachments.map((file) => (
      <li key={file.id} className="max-w-full">
        <FileLink file={file} />
      </li>
    ))}
  </ul>
);
