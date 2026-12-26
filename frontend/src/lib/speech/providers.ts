/** Providers of recognition and voice; who can do which comes from the server. */
const PROVIDER_LABELS: Record<string, string> = {
  openai: 'OpenAI',
  gemini: 'Google Gemini',
  local: 'your own speech server',
};

export const providerLabel = (provider: string | null | undefined): string => PROVIDER_LABELS[provider ?? ''] ?? 'the provider';
