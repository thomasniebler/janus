import type { Meta, StoryObj } from '@storybook/react';
import { MemoryRouter } from 'react-router-dom';
import { expect, userEvent, within } from 'storybook/test';

import { withQueryData } from '../../../test/storybookQueryClient';
import { SearchButton } from '../../layout/SearchButton';
import { SearchPalette } from './SearchPalette';

const HITS = {
  hits: [
    { source: 'mail', id: 7, title: 'Closing days in February', snippet: 'kita@example.org: The daycare is closed on 12 and 13 February.', when: '2026-12-30' },
    { source: 'tasks', id: 3, title: 'Ask the daycare about summer closing days', snippet: '' },
  ],
  searched: ['mail', 'tasks', 'topics'],
  not_searched: [],
};

/** The field is opened by its button; the stories type into it. */
const meta = {
  title: 'Features/Search/SearchPalette',
  component: SearchPalette,
  decorators: [
    (Story) => (
      <MemoryRouter>
        <SearchButton withName className="flex items-center gap-2 rounded-lg border px-3 py-2" />
        <Story />
      </MemoryRouter>
    ),
  ],
} satisfies Meta<typeof SearchPalette>;

export default meta;
type Story = StoryObj<typeof meta>;

const open = async (canvasElement: HTMLElement, text: string) => {
  await userEvent.click(within(canvasElement).getByRole('button', { name: 'Search everything' }));
  const field = await within(document.body).findByRole('combobox', { name: 'Search Janus' });
  if (text) await userEvent.type(field, text);
  return field;
};

export const Empty: Story = {
  decorators: [withQueryData()],
  play: async ({ canvasElement }) => {
    await expect(await open(canvasElement, '')).toHaveFocus();
  },
};

export const PagesAndHits: Story = {
  decorators: [withQueryData((client) => client.setQueryData(['search', 'day'], HITS))],
  play: async ({ canvasElement }) => {
    await open(canvasElement, 'day');
  },
};

export const NothingFound: Story = {
  decorators: [withQueryData((client) => client.setQueryData(['search', 'xyzzy'], { hits: [], searched: ['mail', 'tasks', 'topics'], not_searched: [] }))],
  play: async ({ canvasElement }) => {
    await open(canvasElement, 'xyzzy');
  },
};

export const SourceMissing: Story = {
  decorators: [
    withQueryData((client) =>
      client.setQueryData(['search', 'roof'], { hits: [], searched: ['tasks', 'topics'], not_searched: [{ source: 'mail', reason: 'failed' }] })
    ),
  ],
  play: async ({ canvasElement }) => {
    await open(canvasElement, 'roof');
  },
};
