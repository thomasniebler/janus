import { z } from 'zod';

const answerTier = z.enum(['none', 'existence', 'pointer', 'full']);

// --- Remote A2A agents (JAN-404) ---------------------------------------------

export const a2aAgentSchema = z.looseObject({
  id: z.number().int(),
  name: z.string(),
  base_url: z.string(),
  enabled: z.boolean(),
  card_name: z.string().nullable().optional(),
  card_description: z.string().nullable().optional(),
  protocol_version: z.string().nullable().optional(),
  skills: z.array(z.looseObject({ name: z.string(), description: z.string() })),
  rpc_url: z.string().nullable().optional(),
  token_configured: z.boolean(),
  pairing_configured: z.boolean(),
  last_error: z.string().nullable().optional(),
  last_checked_at: z.string().nullable().optional(),
  connects_itself: z.boolean(),
  inbound: z.looseObject({ enabled: z.boolean(), allowed_tool_ids: z.array(z.string()), auto_tier: answerTier }).nullable().optional(),
  connected: z.boolean(),
  connection_seen_at: z.string().nullable().optional(),
  connection_error: z.string().nullable().optional(),
  created_at: z.string(),
  updated_at: z.string(),
});

export const a2aAgentListSchema = z.array(a2aAgentSchema);

export const a2aPendingAnswerListSchema = z.array(
  z.looseObject({
    id: z.number().int(),
    agent_id: z.number().int(),
    prompt: z.string(),
    next_check_at: z.string(),
    give_up_at: z.string(),
    last_error: z.string().nullable().optional(),
    created_at: z.string(),
  }),
);

// --- Paired A2A peers: who may ask this instance ----------------------------

export const a2aPeerSchema = z.looseObject({
  id: z.number().int(),
  name: z.string(),
  enabled: z.boolean(),
  secret_prefix: z.string(),
  allowed_tool_ids: z.array(z.string()),
  auto_tier: answerTier,
  last_token_at: z.string().nullable().optional(),
  last_request_at: z.string().nullable().optional(),
  request_count: z.number().int(),
  created_at: z.string(),
  updated_at: z.string(),
});

export const a2aPeerListSchema = z.array(a2aPeerSchema);

export const a2aPeerSecretSchema = z.looseObject({ peer: a2aPeerSchema, secret: z.string() });

export const a2aShareableToolListSchema = z.array(z.looseObject({ id: z.string(), name: z.string(), available: z.boolean() }));

export const a2aPeerQuestionSchema = z.looseObject({
  id: z.number().int(),
  peer_id: z.number().int(),
  peer_name: z.string(),
  question: z.string(),
  auto_tier: answerTier,
  status: z.enum(['working', 'awaiting_approval', 'answered', 'declined', 'expired', 'failed']),
  has_context: z.boolean().nullable().optional(),
  pointer: z.string().nullable().optional(),
  draft: z.string().nullable().optional(),
  answer: z.string().nullable().optional(),
  sent: z.string().nullable().optional(),
  expires_at: z.string(),
  decided_at: z.string().nullable().optional(),
  created_at: z.string(),
});

export const a2aPeerQuestionListSchema = z.array(a2aPeerQuestionSchema);
