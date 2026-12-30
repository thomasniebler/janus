import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { characterSampleApi } from '../../lib/characterSample';
import type { CharacterProfileUpdate } from '../../types';
import { CharacterSampleCard } from './CharacterSampleCard';

const draft: CharacterProfileUpdate = {
  name: 'Pip',
  identity: 'A cheeky owl.',
  core_values: ['Be useful'],
  non_negotiables: ['Be honest'],
  traits: [],
};

const renderCard = (character: CharacterProfileUpdate | null = draft, onSubmit = vi.fn()) => {
  const client = new QueryClient({ defaultOptions: { mutations: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <form onSubmit={onSubmit}>
        <CharacterSampleCard getCharacter={() => character} />
      </form>
    </QueryClientProvider>
  );
  return onSubmit;
};

describe('CharacterSampleCard', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    vi.spyOn(characterSampleApi, 'get');
  });

  it('shows how the draft answers the typed message', async () => {
    vi.mocked(characterSampleApi.get).mockResolvedValue({ data: { reply: "Hoo's asking?", error: null } } as never);
    renderCard();
    const user = userEvent.setup();
    await user.clear(screen.getByLabelText('Your message'));
    expect(screen.getByRole('button', { name: 'Hear a sample' })).toBeDisabled();
    await user.type(screen.getByLabelText('Your message'), ' Who are you? ');
    await user.click(screen.getByRole('button', { name: 'Hear a sample' }));

    expect(await screen.findByTestId('character-sample-reply')).toHaveTextContent("Hoo's asking?");
    expect(characterSampleApi.get).toHaveBeenCalledWith(draft, 'Who are you?');
  });

  it('asks on Enter without submitting the form around it', async () => {
    vi.mocked(characterSampleApi.get).mockResolvedValue({ data: { reply: 'Hi.' } } as never);
    const onSubmit = renderCard();
    const notPrevented = fireEvent.keyDown(screen.getByLabelText('Your message'), { key: 'Enter' });
    expect(notPrevented).toBe(false);
    expect(await screen.findByText('Hi.')).toBeInTheDocument();
    expect(onSubmit).not.toHaveBeenCalled();
  });

  it('explains a model failure and a failed request', async () => {
    vi.mocked(characterSampleApi.get).mockResolvedValueOnce({ data: { reply: null, error: 'No model.' } } as never);
    vi.mocked(characterSampleApi.get).mockRejectedValueOnce(new Error('offline'));
    renderCard();
    const user = userEvent.setup();
    await user.click(screen.getByRole('button', { name: 'Hear a sample' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('No model.');
    await user.click(screen.getByRole('button', { name: 'Hear a sample' }));
    expect(await screen.findByText('Could not get a sample reply.')).toBeInTheDocument();
  });

  it('sends nothing while the character is incomplete', async () => {
    renderCard(null);
    await userEvent.setup().click(screen.getByRole('button', { name: 'Hear a sample' }));
    expect(characterSampleApi.get).not.toHaveBeenCalled();
  });
});
