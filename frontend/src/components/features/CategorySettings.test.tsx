import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { mcpApi } from '../../api';
import { CategorySettings } from './CategorySettings';
import { toolRegistrySample } from './triggers/triggerFixtures';
import type { MCPToolCategory } from './toolGroups';

vi.mock('../../api', async (importOriginal) => {
  const { mockApiModule } = await import('../../test/apiMock');
  return mockApiModule(importOriginal);
});

const messaging = toolRegistrySample.categories.find((category) => category.id === 'messaging') as MCPToolCategory;
const messagingTools = toolRegistrySample.builtins.filter((tool) => tool.category === 'messaging');

const renderCard = (category: MCPToolCategory = messaging, tools = messagingTools) =>
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <CategorySettings category={category} tools={tools} />
    </QueryClientProvider>,
  );

describe('CategorySettings', () => {
  beforeEach(() => {
    vi.mocked(mcpApi.setCategoryPolicy).mockResolvedValue({ data: messaging } as never);
  });

  it('shows a row for the reading and for the writing tools the category has, defaulting to Inherit', () => {
    renderCard();

    const card = screen.getByLabelText('Messaging general settings');
    expect(within(card).getByText('Reading')).toBeInTheDocument();
    expect(within(card).getByText('Writing and sending')).toBeInTheDocument();
    expect(screen.getByRole('combobox', { name: 'Unattended: Messaging reading' })).toHaveValue('');
    expect(screen.getByRole('combobox', { name: 'In chat: Messaging writing and sending' })).toHaveValue('');
  });

  it('leaves out the row of a class the category has no tools for', () => {
    renderCard(messaging, messagingTools.filter((tool) => tool.operation === 'read'));

    expect(screen.queryByText('Writing and sending')).not.toBeInTheDocument();
    expect(screen.getByText('Reading')).toBeInTheDocument();
  });

  it('shows the stored values and clears one with Inherit', async () => {
    renderCard({ ...messaging, write: { unattended_allowed: false, chat_mode: 'off' } });
    const unattended = screen.getByRole('combobox', { name: 'Unattended: Messaging writing and sending' });
    expect(unattended).toHaveValue('off');
    expect(screen.getByRole('combobox', { name: 'In chat: Messaging writing and sending' })).toHaveValue('off');

    await userEvent.selectOptions(unattended, '');

    await waitFor(() =>
      expect(mcpApi.setCategoryPolicy).toHaveBeenCalledWith('messaging', 'write', { unattended_allowed: null }),
    );
  });

  it('turns reading off without asking', async () => {
    renderCard();

    await userEvent.selectOptions(screen.getByRole('combobox', { name: 'Unattended: Messaging reading' }), 'off');

    await waitFor(() =>
      expect(mcpApi.setCategoryPolicy).toHaveBeenCalledWith('messaging', 'read', { unattended_allowed: false }),
    );
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });

  it('asks before allowing the writing tools unattended, and saves nothing when cancelled', async () => {
    renderCard();
    const select = screen.getByRole('combobox', { name: 'Unattended: Messaging writing and sending' });

    await userEvent.selectOptions(select, 'allowed');

    const dialog = screen.getByRole('dialog', { name: 'Allow unattended use?' });
    expect(dialog).toHaveTextContent('Every Messaging tool that writes or sends');
    await userEvent.click(screen.getByRole('button', { name: 'Cancel' }));
    expect(mcpApi.setCategoryPolicy).not.toHaveBeenCalled();
    expect(select).toHaveValue('');

    await userEvent.selectOptions(select, 'allowed');
    await userEvent.click(screen.getByRole('button', { name: 'Allow' }));
    await waitFor(() =>
      expect(mcpApi.setCategoryPolicy).toHaveBeenCalledWith('messaging', 'write', { unattended_allowed: true }),
    );
  });

  it('sets the In chat value of a class', async () => {
    renderCard();

    await userEvent.selectOptions(screen.getByRole('combobox', { name: 'In chat: Messaging writing and sending' }), 'always');

    await waitFor(() =>
      expect(mcpApi.setCategoryPolicy).toHaveBeenCalledWith('messaging', 'write', { chat_mode: 'always' }),
    );
  });

  it('shows the error when the change is refused', async () => {
    vi.mocked(mcpApi.setCategoryPolicy).mockRejectedValue({ response: { data: { detail: 'Unknown tool category.' } } });
    renderCard();

    await userEvent.selectOptions(screen.getByRole('combobox', { name: 'Unattended: Messaging reading' }), 'off');

    expect(await screen.findByRole('alert')).toHaveTextContent('Unknown tool category.');
  });
});
