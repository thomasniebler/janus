import type { Parsed } from './apiValidation';
import { parseResponse } from './apiValidation';
import api from './httpClient';
import { chatAttachmentSchema } from './knowledgeSchemas';
import { apiBaseUrl } from './network';

/** A file the user attached to a chat message. */
export interface ChatAttachment {
  id: string;
  kind: 'image' | 'document';
  name: string;
  mime_type: string;
  size_bytes: number;
}

/** Files one message can carry (`MAX_ATTACHMENTS` in the backend's `page_context.py`). */
export const MAX_ATTACHMENTS = 6;

/**
 * What the file dialog offers. The image types are listed one by one, because iOS then hands over
 * a JPEG instead of a HEIC photo, which no model reads.
 */
export const ATTACHMENT_ACCEPT =
  'image/jpeg,image/png,image/webp,image/gif,.pdf,.docx,.xlsx,.pptx,.txt,.md,.csv,.html,.eml';

/** Longest edge of an uploaded photo; models scale larger ones down anyway. */
const MAX_IMAGE_EDGE = 2048;
/** A PNG up to this size is sent as it is, so the text on a screenshot stays sharp. */
const MAX_PNG_BYTES = 3_000_000;
const JPEG_QUALITY = 0.88;

export const chatAttachmentApi = {
  upload: (file: File): Parsed<ChatAttachment> => {
    const form = new FormData();
    form.append('file', file);
    return parseResponse(chatAttachmentSchema)(api.post('/api/chat/attachments', form));
  },
  remove: (id: string) => api.delete<void>(`/api/chat/attachments/${id}`),
};

export const attachmentUrl = (attachment: ChatAttachment): string => `${apiBaseUrl}/api/chat/attachments/${attachment.id}`;

const toBlob = (canvas: HTMLCanvasElement): Promise<Blob | null> =>
  new Promise((resolve) => canvas.toBlob(resolve, 'image/jpeg', JPEG_QUALITY));

/**
 * The file to upload for `file`. A photo is drawn anew, upright and at a size models use, which also
 * leaves out where it was taken. A file the browser cannot draw goes as it is; the server then decides.
 */
export const prepareAttachment = async (file: File): Promise<File> => {
  if (!file.type.startsWith('image/')) return file;
  try {
    const bitmap = await createImageBitmap(file, { imageOrientation: 'from-image' });
    const scale = Math.min(1, MAX_IMAGE_EDGE / Math.max(bitmap.width, bitmap.height));
    if (file.type === 'image/png' && scale === 1 && file.size <= MAX_PNG_BYTES) return file;
    const canvas = document.createElement('canvas');
    canvas.width = Math.max(1, Math.round(bitmap.width * scale));
    canvas.height = Math.max(1, Math.round(bitmap.height * scale));
    const context = canvas.getContext('2d');
    if (!context) return file;
    context.fillStyle = '#fff'; // JPEG has no transparency
    context.fillRect(0, 0, canvas.width, canvas.height);
    context.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
    bitmap.close();
    const blob = await toBlob(canvas);
    return blob ? new File([blob], `${file.name.replace(/\.[^.]*$/, '')}.jpg`, { type: 'image/jpeg' }) : file;
  } catch {
    return file;
  }
};

const isAttachment = (value: unknown): value is ChatAttachment => chatAttachmentSchema.safeParse(value).success;

/** The attachments in an untyped list of a socket frame or of the browser's storage. */
export const toChatAttachments = (value: unknown): ChatAttachment[] => (Array.isArray(value) ? value.filter(isAttachment) : []);
