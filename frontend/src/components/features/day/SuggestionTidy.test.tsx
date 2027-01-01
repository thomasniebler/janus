import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { plannerSuggestionBulkApi } from '../../../plannerSuggestionsApi';
import { SuggestionTidy } from './SuggestionTidy';

// Spies on the one real module object: the test files share their modules (`isolate: false`).
const spies = (duplicates: number) => ({
  duplicates: vi.spyOn(plannerSuggestionBulkApi, 'duplicates').mockResolvedValue({ data: { groups: duplicates, duplicates } } as never),
  dismissDuplicates: vi.spyOn(plannerSuggestionBulkApi, 'dismissDuplicates').mockResolvedValue({ data: { dismissed_ids: [1] } } as never),
  dismiss: vi.spyOn(plannerSuggestionBulkApi, 'dismiss').mockResolvedValue({ data: { dismissed_ids: [1, 2, 3] } } as never),
});

const renderTidy = (count: number, onSkipped = vi.fn()) => {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <SuggestionTidy count={count} onSkipped={onSkipped} />
    </QueryClientProvider>
  );
  return onSkipped;
};

describe('SuggestionTidy', () => {
  afterEach(() => vi.restoreAllMocks());

  it('is absent for a single suggestion and asks the server nothing', () => {
    const api = spies(0);
    renderTidy(1);
    expect(screen.queryByRole('button')).not.toBeInTheDocument();
    expect(api.duplicates).not.toHaveBeenCalled();
  });

  it('skips the older copies of duplicates', async () => {
    const api = spies(1);
    const onSkipped = renderTidy(3);
    await userEvent.setup().click(await screen.findByRole('button', { name: 'Skip 1 duplicate' }));
    await waitFor(() => expect(onSkipped).toHaveBeenCalled());
    expect(api.dismissDuplicates).toHaveBeenCalledTimes(1);
    expect(api.dismiss).not.toHaveBeenCalled();
  });

  it('skips all only after asking, and offers no duplicate cleanup without duplicates', async () => {
    const api = spies(0);
    const onSkipped = renderTidy(3);
    const user = userEvent.setup();
    await waitFor(() => expect(api.duplicates).toHaveBeenCalled());
    expect(screen.queryByRole('button', { name: /duplicate/ })).not.toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: 'Skip all' }));
    const dialog = screen.getByRole('dialog', { name: 'Skip all suggestions?' });
    await user.click(within(dialog).getByRole('button', { name: 'Cancel' }));
    expect(api.dismiss).not.toHaveBeenCalled();

    await user.click(screen.getByRole('button', { name: 'Skip all' }));
    await user.click(within(screen.getByRole('dialog', { name: 'Skip all suggestions?' })).getByRole('button', { name: 'Skip all' }));
    await waitFor(() => expect(onSkipped).toHaveBeenCalled());
    expect(api.dismiss).toHaveBeenCalledWith({ all_pending: true });
  });
});
