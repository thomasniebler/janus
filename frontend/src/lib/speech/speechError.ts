import axios from 'axios';

/** What the server said went wrong with a recording, if it said so. */
export const speechErrorDetail = (cause: unknown): string | null => {
  const detail = axios.isAxiosError(cause) ? (cause.response?.data as { detail?: unknown } | undefined)?.detail : null;
  return typeof detail === 'string' ? `Speech recognition failed: ${detail}.` : null;
};
