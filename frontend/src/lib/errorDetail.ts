import axios from 'axios';

/** What the backend says went wrong; validation errors carry a list instead of a text and give `fallback`. */
export const errorDetail = (error: unknown, fallback: string): string => {
  const detail = axios.isAxiosError<{ detail?: unknown } | undefined>(error) ? error.response?.data?.detail : undefined;
  return typeof detail === 'string' && detail ? detail : fallback;
};
