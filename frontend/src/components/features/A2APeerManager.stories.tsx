import type { QueryClient } from '@tanstack/react-query';
import type { Meta, StoryObj } from '@storybook/react';
import { a2aPeersApi } from '../../a2aPeersApi';
import { neverResolving, withApiOverride, withQueryData } from '../../test/storybookQueryClient';
import type { A2APeer } from '../../types';
import { A2APeerManager } from './A2APeerManager';

const tools = [
  { id: 'calendar', name: 'Calendar tools' },
  { id: 'mail', name: 'Mail tools' },
  { id: 'knowledge', name: 'Knowledge graph' },
  { id: 'wiki', name: 'Wiki' },
];

const base: A2APeer = {
  id: 1,
  name: 'Private laptop',
  enabled: true,
  secret_prefix: 'jpair_Q7xk',
  allowed_tool_ids: ['calendar', 'mail', 'knowledge'],
  auto_tier: 'full',
  last_token_at: '2026-12-01T09:00:00Z',
  last_request_at: '2026-12-01T09:01:00Z',
  request_count: 14,
  created_at: '2026-11-20T00:00:00Z',
  updated_at: '2026-12-01T09:01:00Z',
};

const peers: A2APeer[] = [
  base,
  { ...base, id: 2, name: 'Anna (colleague)', secret_prefix: 'jpair_Ab3x', allowed_tool_ids: ['calendar', 'wiki'], auto_tier: 'pointer', request_count: 3 },
  { ...base, id: 3, name: 'Old tablet', enabled: false, secret_prefix: 'jpair_Zz91', allowed_tool_ids: [], auto_tier: 'none', request_count: 0, last_request_at: null },
];

const seed = (data: A2APeer[]) => (queryClient: QueryClient) => {
  queryClient.setQueryData(['a2a-peers'], data);
  queryClient.setQueryData(['a2a-peer-tools'], tools);
};

const meta = {
  title: 'Features/A2APeerManager',
  component: A2APeerManager,
} satisfies Meta<typeof A2APeerManager>;

export default meta;

type Story = StoryObj<typeof meta>;

/** Your own instance with full answers, a colleague limited to pointers, and a switched-off peer sharing nothing. */
export const Populated: Story = { decorators: [withQueryData(seed(peers))] };

/** No peers: this instance answers nobody and its agent card is not published. */
export const Empty: Story = { decorators: [withQueryData(seed([]))] };

export const Loading: Story = {
  decorators: [withQueryData(), withApiOverride(a2aPeersApi, 'list', () => neverResolving())],
};

export const Unavailable: Story = {
  decorators: [withQueryData(), withApiOverride(a2aPeersApi, 'list', () => Promise.reject(new Error('unavailable')))],
};
