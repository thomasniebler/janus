import type { AgentMemoryFact } from '../../../types';

/** A fact the user confirmed, unless `extra` says otherwise. */
export const fact = (id: number, summary: string, extra: Partial<AgentMemoryFact> = {}): AgentMemoryFact => ({
  id, summary, detail: null, source: 'user', status: 'active', source_conversation_id: null, compacted_into_id: null,
  created_at: '2026-12-27T20:00:00', updated_at: '2026-12-27T20:00:00', last_accessed_at: null, verification: 'confirmed', category: null, ...extra,
});

/** An old fact Janus keeps using and asks about again. */
export const aged = (id: number, summary: string, extra: Partial<AgentMemoryFact> = {}): AgentMemoryFact =>
  fact(id, summary, { source: 'agent', created_at: '2026-03-02T09:00:00', access_count: 12, confirm_asked_at: '2026-12-20T03:00:00', ...extra });

/** A fact Janus learned from a chat just now, which it asks about. */
export const learned = (id: number, summary: string, extra: Partial<AgentMemoryFact> = {}): AgentMemoryFact =>
  fact(id, summary, {
    source: 'agent', verification: 'unverified', source_conversation_id: 4, created_at: new Date(Date.now() - 3_600_000).toISOString(), ...extra,
  });
