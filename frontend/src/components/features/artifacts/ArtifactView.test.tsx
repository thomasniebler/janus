import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import type { AxiosResponse } from 'axios';
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, useLocation } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import { ChatSessionContext } from '../../../contexts/chatSession';
import { artifactsApi } from '../../../lib/artifactsApi';
import { chatSession } from '../../../test/chatFixtures';
import { SidePanelContext, type SidePanelValue } from '../side-panel/sidePanel';
import { UIBlockView } from '../ui-blocks/UIBlockView';
import { ArtifactsTab } from './ArtifactsTab';
import { comparisonContent, comparisonDetail, letter, letterContent, letterDetail, quoteComparison, unreadContent } from './artifactFixtures';

const answer = <T,>(data: T) => ({ data }) as AxiosResponse<T>;
const setDraft = vi.fn();

const Where = () => {
  const { pathname, search } = useLocation();
  return <output data-testid="where">{pathname + search}</output>;
};

const show = (ui: React.ReactNode, at = '/memory?tab=artifacts') =>
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <ChatSessionContext.Provider value={chatSession({ setDraft })}>
        <MemoryRouter initialEntries={[at]}>
          {ui}
          <Where />
        </MemoryRouter>
      </ChatSessionContext.Provider>
    </QueryClientProvider>
  );

const block = { id: 'blk_1', version: 1, type: 'artifact', artifact_id: 51, kind: 'google_sheet', title: 'Quotes', artifact_version: 2 };

beforeEach(() => {
  vi.restoreAllMocks();
  setDraft.mockReset();
  vi.spyOn(artifactsApi, 'list').mockResolvedValue(answer([quoteComparison, letter]));
  vi.spyOn(artifactsApi, 'get').mockImplementation(async (id) => answer(id === 51 ? comparisonDetail : letterDetail));
  vi.spyOn(artifactsApi, 'version').mockImplementation(async (id, number) =>
    answer(id === 53 ? letterContent : number === 3 ? comparisonContent : { ...unreadContent, number })
  );
});

describe('artifacts', () => {
  it('lists what Janus made, finds it by title and opens it', async () => {
    const user = userEvent.setup();
    show(<ArtifactsTab />);
    expect(await screen.findByRole('link', { name: /quote comparison/i })).toHaveTextContent('Google Sheet, version 3');
    vi.mocked(artifactsApi.list).mockResolvedValue(answer([]));
    await user.type(screen.getByLabelText('Search artifacts'), 'boat');
    expect(await screen.findByText('No artifact has this in its title.')).toBeInTheDocument();
    expect(artifactsApi.list).toHaveBeenLastCalledWith('boat');
    vi.mocked(artifactsApi.list).mockResolvedValue(answer([letter]));
    await user.clear(screen.getByLabelText('Search artifacts'));
    await user.type(screen.getByLabelText('Search artifacts'), 'land');
    await user.click(await screen.findByRole('link', { name: /letter to the landlord/i }));
    expect(await screen.findByText(/we would like to renew/i)).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'All artifacts' }));
    expect(screen.getByTestId('where')).toHaveTextContent('/memory?tab=artifacts');
  });

  it('shows an older version, and says when there is no preview of it', async () => {
    const user = userEvent.setup();
    show(<ArtifactsTab />, '/memory?tab=artifacts&artifact=51');
    expect(await screen.findByRole('cell', { name: '620 €' })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /open in google sheets/i })).toHaveAttribute('href', quoteComparison.external_url);
    const older = screen.getByRole('button', { name: /version 2, delivery times added/i });
    expect(older).toHaveTextContent('from “Watch for mail from the fitter”');
    await user.click(older);
    expect(await screen.findByText(/there is no preview of this version/i)).toBeInTheDocument();
    expect(within(older).getByText('Shown')).toBeInTheDocument();
  });

  it('starts the wish for a change in the chat input, by id only', async () => {
    show(<ArtifactsTab />, '/memory?tab=artifacts&artifact=53');
    await userEvent.setup().click(await screen.findByRole('button', { name: 'Ask for a change' }));
    expect(setDraft).toHaveBeenCalledWith('Please change artifact 53: ');
    expect(screen.getByTestId('where')).toHaveTextContent('/chat');
  });

  it('deletes only after a question, and says that a Google file stays', async () => {
    const user = userEvent.setup();
    const remove = vi.spyOn(artifactsApi, 'remove').mockResolvedValue(answer(undefined));
    show(<ArtifactsTab />, '/memory?tab=artifacts&artifact=51');
    await user.click(await screen.findByRole('button', { name: 'Delete Quote comparison' }));
    const question = screen.getByRole('dialog');
    expect(question).toHaveTextContent('stays in your Google Drive');
    expect(remove).not.toHaveBeenCalled();
    await user.click(within(question).getByRole('button', { name: 'Delete' }));
    await waitFor(() => expect(screen.getByTestId('where')).toHaveTextContent(/^\/memory\?tab=artifacts$/));
    expect(remove).toHaveBeenCalledWith(51);
  });

  it('is a card in the chat that opens beside it, and names the newer version', async () => {
    const openArtifact = vi.fn();
    show(
      <SidePanelContext.Provider value={{ openArtifact } as unknown as SidePanelValue}>
        <UIBlockView block={block} />
      </SidePanelContext.Provider>
    );
    const card = await screen.findByRole('region', { name: 'Artifact, Google Sheet' });
    await waitFor(() => expect(card).toHaveTextContent('Version 2, delivery times added'));
    expect(card).toHaveTextContent('now at version 3');
    await userEvent.setup().click(within(card).getByRole('button', { name: 'Open Quote comparison' }));
    expect(openArtifact).toHaveBeenCalledWith(51);
  });

  it('keeps a line for a deleted artifact, without a way to open it', async () => {
    vi.mocked(artifactsApi.get).mockRejectedValue(new Error('404'));
    show(<UIBlockView block={block} />);
    expect(await screen.findByText('It no longer exists.')).toBeInTheDocument();
    expect(screen.queryByRole('link', { name: /open/i })).toBeNull();
  });

  it('gives an image in the chat the way to its artifact', () => {
    show(<UIBlockView block={{ id: 'blk_2', version: 1, type: 'image', alt: 'Plan', url: '/api/images/plan', artifact_id: 52 }} />);
    expect(screen.getByRole('link', { name: 'Open' })).toHaveAttribute('href', '/memory?tab=artifacts&artifact=52');
  });
});
