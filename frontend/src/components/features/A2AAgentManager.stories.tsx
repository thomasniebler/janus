import type { QueryClient } from '@tanstack/react-query';
import type { Meta, StoryObj } from '@storybook/react';
import { a2aApi } from '../../a2aApi';
import { neverResolving, withApiOverride, withQueryData } from '../../test/storybookQueryClient';
import type { A2AAgent, A2APendingAnswer } from '../../types';
import { A2AAgentManager } from './A2AAgentManager';

const base: A2AAgent = {
  id: 1,
  name: 'Research agent',
  base_url: 'https://research.example.com',
  enabled: true,
  card_name: 'Research Agent',
  card_description: 'Finds and summarizes papers.',
  protocol_version: '1.0',
  skills: [
    { name: 'Literature search', description: 'Finds papers on a topic' },
    { name: 'Summaries', description: 'Summarizes a paper' },
  ],
  rpc_url: 'https://research.example.com/a2a/v1',
  token_configured: true,
  pairing_configured: false,
  last_error: null,
  last_checked_at: '2026-11-25T10:00:00Z',
  connects_itself: false,
  connected: false,
  created_at: '2026-11-20T00:00:00Z',
  updated_at: '2026-11-25T10:00:00Z',
};

const agents: A2AAgent[] = [
  base,
  { ...base, id: 2, name: 'Support desk', base_url: 'https://support.example.com', enabled: false, token_configured: false, protocol_version: '0.3.0', skills: [] },
  { ...base, id: 3, name: 'Gone agent', base_url: 'https://gone.example.com', enabled: false, card_name: null, protocol_version: null, skills: [], rpc_url: null, token_configured: false, last_error: 'no agent card found (the remote agent returned HTTP 404)' },
];

const seed = (data: A2AAgent[], pending: A2APendingAnswer[] = []) => (queryClient: QueryClient) => {
  queryClient.setQueryData(['a2a-agents'], data);
  queryClient.setQueryData(['a2a-pending'], pending);
};

const meta = {
  title: 'Features/A2AAgentManager',
  component: A2AAgentManager,
} satisfies Meta<typeof A2AAgentManager>;

export default meta;

type Story = StoryObj<typeof meta>;

/** Switched on, switched off, and one whose card could not be fetched (cannot be switched on). */
export const Populated: Story = { decorators: [withQueryData(seed(agents))] };

export const Empty: Story = { decorators: [withQueryData(seed([]))] };

export const Loading: Story = {
  decorators: [withQueryData(), withApiOverride(a2aApi, 'list', () => neverResolving())],
};

export const Unavailable: Story = {
  decorators: [withQueryData(), withApiOverride(a2aApi, 'list', () => Promise.reject(new Error('unavailable')))],
};

/** Another Janus added with a pairing secret, and one question still waiting for its owner's approval. */
export const PairedWithPendingAnswer: Story = {
  decorators: [
    withQueryData(
      seed(
        [{ ...base, id: 4, name: 'Work Janus', base_url: 'https://janus.work.example', card_name: 'Janus', token_configured: false, pairing_configured: true, skills: [] }],
        [{ id: 1, agent_id: 4, prompt: 'Who leads the VPN migration?', next_check_at: '2026-12-01T12:10:00Z', give_up_at: '2026-12-09T12:00:00Z', last_error: null, created_at: '2026-12-01T12:00:00Z' }],
      ),
    ),
  ],
};

/** The card was fetched, but the other Janus refused the pairing secret: a new one can be saved. */
export const RefusedPairingSecret: Story = {
  decorators: [
    withQueryData(
      seed([{ ...base, id: 5, name: 'Work Janus', enabled: false, base_url: 'https://janus.work.example', card_name: 'Janus', token_configured: false, pairing_configured: true, skills: [], last_error: 'the remote agent refused the pairing secret (it may have been rotated or revoked)' }]),
    ),
  ],
};

const paired: A2AAgent = { ...base, id: 6, name: 'Hosted Janus', base_url: 'https://janus.example.com', card_name: 'Janus', token_configured: false, pairing_configured: true, skills: [] };
const inbound: A2AAgent['inbound'] = { enabled: true, allowed_tool_ids: ['mail'], auto_tier: 'pointer' };

/** The paired Janus may ask this one too: connected, unreachable, and switched on without sharing anything. */
export const MayAskMeToo: Story = {
  decorators: [
    withQueryData(
      seed([
        { ...paired, inbound, connected: true, connection_seen_at: '2026-12-27T18:00:00Z' },
        { ...paired, id: 7, name: 'Unreachable Janus', inbound, connection_seen_at: '2026-12-27T09:00:00Z', connection_error: 'the remote agent could not be reached' },
        { ...paired, id: 8, name: 'Nothing shared', inbound: { ...inbound, allowed_tool_ids: [] }, connected: true, connection_seen_at: '2026-12-27T18:00:00Z' },
      ]),
    ),
  ],
};

/** The reachable side: a paired computer that connects by itself, once connected and once away. */
export const ConnectsByItself: Story = {
  decorators: [
    withQueryData(
      seed([
        { ...paired, id: 9, name: 'My laptop', base_url: '', card_name: null, rpc_url: null, pairing_configured: false, connects_itself: true, connected: true, connection_seen_at: '2026-12-27T18:00:00Z' },
        { ...paired, id: 10, name: 'Old laptop', base_url: '', card_name: null, rpc_url: null, pairing_configured: false, connects_itself: true, connection_seen_at: '2026-12-20T18:00:00Z' },
      ]),
    ),
  ],
};
