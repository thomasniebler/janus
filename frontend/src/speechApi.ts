import { z } from 'zod';
import api from './lib/httpClient';
import { parseResponse } from './lib/apiValidation';
import type { Parsed } from './lib/apiValidation';

/** Who recognises speech and who reads aloud (`null` = the browser); `*_ready` = the server can do it now. */
export const speechStatusSchema = z.looseObject({
  speech_provider: z.string().nullable().optional(),
  speech_model: z.string().nullable().optional(),
  speech_language: z.string().nullable().optional(),
  speech_ready: z.boolean(),
  voice_provider: z.string().nullable().optional(),
  voice_model: z.string().nullable().optional(),
  voice_name: z.string().nullable().optional(),
  voice_ready: z.boolean(),
  speech_base_url: z.string().nullable().optional(),
  speech_default_models: z.record(z.string(), z.string()),
  voice_default_models: z.record(z.string(), z.string()),
  voice_default_names: z.record(z.string(), z.string()),
  max_spoken_chars: z.number().int().positive(),
});

export type SpeechStatus = z.infer<typeof speechStatusSchema>;

export type SpeechUpdate = Partial<
  Pick<
    SpeechStatus,
    | 'speech_provider'
    | 'speech_model'
    | 'speech_language'
    | 'speech_base_url'
    | 'voice_provider'
    | 'voice_model'
    | 'voice_name'
  >
>;

const transcriptSchema = z.looseObject({ text: z.string() });

export const speechQueryKey = ['speech'] as const;

export const speechApi = {
  status: (): Parsed<SpeechStatus> => parseResponse(speechStatusSchema)(api.get('/api/speech')),
  update: (update: SpeechUpdate): Parsed<SpeechStatus> => parseResponse(speechStatusSchema)(api.put('/api/speech', update)),
  /** The words in a recording, recognised in the context of the conversation. */
  transcribe: async (audio: Blob, conversationId: number | null, signal: AbortSignal): Promise<string> => {
    const form = new FormData();
    form.append('audio', audio, 'speech');
    if (conversationId !== null) form.append('conversation_id', String(conversationId));
    return (await parseResponse(transcriptSchema)(api.post('/api/speech/transcribe', form, { signal }))).data.text.trim();
  },
  /** `text` read aloud, as an audio file. */
  speak: async (text: string, signal: AbortSignal): Promise<ArrayBuffer> =>
    (await api.post<ArrayBuffer>('/api/speech/speak', { text }, { responseType: 'arraybuffer', signal })).data,
};
