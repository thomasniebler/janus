import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { speechApi, type SpeechStatus } from '../../speechApi';
import { SpeechConfig } from './SpeechConfig';
import { speechStatus } from './speechFixtures';

beforeEach(() => {
  vi.spyOn(speechApi, 'status');
  vi.spyOn(speechApi, 'update').mockImplementation(async (update) => ({ data: speechStatus(update) }) as never);
});
afterEach(() => vi.restoreAllMocks());

const renderIt = (status: Partial<SpeechStatus> = {}, isAdmin = true) => {
  vi.mocked(speechApi.status).mockResolvedValue({ data: speechStatus(status) } as never);
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <SpeechConfig isAdmin={isAdmin} />
    </QueryClientProvider>
  );
  return userEvent.setup();
};

describe('SpeechConfig', () => {
  it('lets every provider listen, and saves only what changed', async () => {
    const user = renderIt();
    const recognition = await screen.findByLabelText<HTMLSelectElement>('Speech recognition');
    expect([...recognition.options].map((option) => option.value)).toEqual(['', 'openai', 'gemini', 'local']);

    await user.selectOptions(recognition, 'openai');
    await user.selectOptions(screen.getByLabelText('Language you speak'), 'de-DE');
    expect(screen.getByLabelText('Recognition model')).toHaveAttribute('placeholder', 'gpt-transcribe');
    expect(screen.getByTestId('speech-cloud-hint')).toHaveTextContent('OpenAI');
    await user.click(screen.getByRole('button', { name: 'Save speech settings' }));

    expect(speechApi.update).toHaveBeenCalledWith({ speech_provider: 'openai', speech_model: null, speech_language: 'de-DE' });
    expect(await screen.findByText('Speech settings saved.')).toBeInTheDocument();
    // Saved without a key: the card says who does the work meanwhile.
    expect(screen.getByTestId('speech-key-missing')).toHaveTextContent('No OpenAI API key');
  });

  it('does not offer OpenAI as a voice, and drops a voice that belonged to another provider', async () => {
    const user = renderIt({ voice_provider: 'gemini', voice_name: 'Puck', voice_ready: true });
    const voice = await screen.findByLabelText('Voice for spoken replies');
    expect(screen.getByRole('option', { name: /OpenAI \(is shutting/ })).toBeDisabled();
    await user.selectOptions(voice, 'local');
    await user.type(screen.getByLabelText('Address of your speech server'), 'http://nas:8000/v1');
    await user.click(screen.getByRole('button', { name: 'Save speech settings' }));
    expect(speechApi.update).toHaveBeenCalledWith({
      voice_provider: 'local',
      voice_model: null,
      voice_name: null,
      speech_base_url: 'http://nas:8000/v1',
    });
    expect(screen.queryByTestId('speech-cloud-hint')).not.toBeInTheDocument();
  });

  it('shows why the server refused', async () => {
    vi.mocked(speechApi.update).mockRejectedValue(
      Object.assign(new Error('x'), { isAxiosError: true, response: { data: { detail: 'your own speech server needs its address' } } })
    );
    const user = renderIt();
    await user.selectOptions(await screen.findByLabelText('Speech recognition'), 'local');
    await user.click(screen.getByRole('button', { name: 'Save speech settings' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('needs its address');
  });

  it('is read-only without administrator rights, but still explains itself', async () => {
    const user = renderIt({ speech_provider: 'local', voice_provider: 'local' }, false);
    expect(await screen.findByLabelText('Speech recognition')).toBeDisabled();
    for (const field of [...screen.getAllByRole('combobox'), ...screen.getAllByRole('textbox')]) {
      expect(field).toBeDisabled();
    }
    await user.click(screen.getByRole('button', { name: 'Help: Address of your speech server' }));
    expect(screen.getByText(/Nothing leaves your network/)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Save speech settings' })).not.toBeInTheDocument();
  });
});
