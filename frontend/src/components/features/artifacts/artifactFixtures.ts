import type { ArtifactContent, ArtifactDetail } from '../../../lib/artifactsApi';
import type { ArtifactSummary } from '../../../lib/topicLinksApi';

const kitchen = { id: 1, title: 'Kitchen renovation' };

export const quoteComparison: ArtifactSummary = {
  id: 51,
  kind: 'google_sheet',
  title: 'Quote comparison',
  version: 3,
  note: 'fitting costs added',
  image_url: null,
  external_url: 'https://docs.google.com/spreadsheets/d/abc',
  topic: kitchen,
  updated_at: '2026-12-30T08:00:00Z',
};

export const floorPlan: ArtifactSummary = {
  id: 52,
  kind: 'image',
  title: 'Floor plan sketch',
  version: 2,
  note: null,
  image_url: '/api/images/plan',
  external_url: null,
  topic: kitchen,
  updated_at: '2026-12-29T08:00:00Z',
};

export const letter: ArtifactSummary = {
  id: 53,
  kind: 'text',
  title: 'Letter to the landlord',
  version: 1,
  note: null,
  image_url: null,
  external_url: null,
  topic: null,
  updated_at: '2026-12-28T08:00:00Z',
};

export const comparisonDetail: ArtifactDetail = {
  ...quoteComparison,
  versions: [
    { number: 3, note: 'fitting costs added', created_at: '2026-12-30T08:00:00Z', source: { kind: 'chat', id: 11, title: 'Compare the three quotes' } },
    { number: 2, note: 'delivery times added', created_at: '2026-12-30T07:41:00Z', source: { kind: 'automation', id: 31, title: 'Watch for mail from the fitter' } },
    { number: 1, note: null, created_at: '2026-12-29T10:00:00Z', source: null },
  ],
};

export const letterDetail: ArtifactDetail = {
  ...letter,
  versions: [{ number: 1, note: null, created_at: '2026-12-28T08:00:00Z', source: { kind: 'chat', id: 11, title: 'Main chat' } }],
};

const nothing = { text: null, block: null, image_url: null };

export const comparisonContent: ArtifactContent = {
  ...nothing,
  number: 3,
  block: {
    id: 'blk_1',
    version: 1,
    type: 'table',
    columns: ['What', 'Quote 1', 'Quote 2', 'Quote 3'],
    rows: [
      ['Price', '9,400 €', '8,950 €', '10,200 €'],
      ['Delivery', '8 weeks', '5 weeks', '6 weeks'],
      ['Fitting', 'included', '620 €', 'included'],
    ],
  },
};

/** A version of a Google file that could not be read again. */
export const unreadContent: ArtifactContent = { ...nothing, number: 2 };

export const letterContent: ArtifactContent = {
  ...nothing,
  number: 1,
  text: 'Dear Ms Miller,\n\nwe would like to renew the **kitchen** in March.\n\n- The pipes stay where they are.\n- The fitter needs two days.',
};
