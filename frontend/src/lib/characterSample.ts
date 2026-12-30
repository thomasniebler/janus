import api from '../api';
import type { CharacterProfileUpdate } from '../types';
import { parseResponse } from './apiValidation';
import type { Parsed } from './apiValidation';
import { characterSampleSchema } from './runtimeSchemas';

export interface CharacterSample {
  reply?: string | null;
  error?: string | null;
}

export const characterSampleApi = {
  /** One answer to `message` as the (unsaved) character; the server stores nothing. */
  get: (character: CharacterProfileUpdate, message: string): Parsed<CharacterSample> =>
    parseResponse(characterSampleSchema)(api.post('/api/character/sample', { character, message })),
};
