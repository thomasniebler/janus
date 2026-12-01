import type { components } from './generated/api';
import * as rt from './lib/a2aSchemas';
import api from './lib/httpClient';
import { parseResponse } from './lib/apiValidation';
import type { Parsed } from './lib/apiValidation';
import type { A2APeer, A2APeerQuestion, A2APeerSecret, A2AShareableTool } from './types';

type QuestionStatus = A2APeerQuestion['status'];

/** Paired peers that may ask this instance questions, and the owner's approval queue for their questions. */
export const a2aPeersApi = {
  list: (): Parsed<A2APeer[]> => parseResponse(rt.a2aPeerListSchema)(api.get('/api/a2a/peers')),
  shareableTools: (): Parsed<A2AShareableTool[]> =>
    parseResponse(rt.a2aShareableToolListSchema)(api.get('/api/a2a/peers/shareable-tools')),
  /** Pair a peer; the response is the only time its pairing secret is shown. */
  create: (data: components['schemas']['A2APeerCreate']): Parsed<A2APeerSecret> =>
    parseResponse(rt.a2aPeerSecretSchema)(api.post('/api/a2a/peers', data)),
  update: (id: number, data: Partial<components['schemas']['A2APeerUpdate']>): Parsed<A2APeer> =>
    parseResponse(rt.a2aPeerSchema)(api.patch(`/api/a2a/peers/${id}`, data)),
  rotateSecret: (id: number): Parsed<A2APeerSecret> =>
    parseResponse(rt.a2aPeerSecretSchema)(api.post(`/api/a2a/peers/${id}/rotate-secret`)),
  remove: (id: number) => api.delete(`/api/a2a/peers/${id}`),
  questions: (status?: QuestionStatus): Parsed<A2APeerQuestion[]> =>
    parseResponse(rt.a2aPeerQuestionListSchema)(api.get('/api/a2a/peers/questions', { params: status ? { status } : {} })),
  /** Send the draft, or `answer` instead when the owner edited it. */
  approve: (id: number, answer?: string): Parsed<A2APeerQuestion> =>
    parseResponse(rt.a2aPeerQuestionSchema)(api.post(`/api/a2a/peers/questions/${id}/approve`, { answer })),
  decline: (id: number): Parsed<A2APeerQuestion> =>
    parseResponse(rt.a2aPeerQuestionSchema)(api.post(`/api/a2a/peers/questions/${id}/decline`)),
};
