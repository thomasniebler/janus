import { ChartColumn, FileText, Image, Sheet, Table, type LucideIcon } from 'lucide-react';

import type { ArtifactSummary } from '../../../lib/topicLinksApi';

export type ArtifactKind = ArtifactSummary['kind'];

const KINDS: Record<ArtifactKind, { name: string; icon: LucideIcon }> = {
  text: { name: 'Text', icon: FileText },
  table: { name: 'Table', icon: Table },
  chart: { name: 'Chart', icon: ChartColumn },
  image: { name: 'Image', icon: Image },
  google_doc: { name: 'Google Doc', icon: FileText },
  google_sheet: { name: 'Google Sheet', icon: Sheet },
};

/** The name and icon of a kind; one this version of the app does not know reads as a text. */
export const kindOf = (kind: string) => (Object.hasOwn(KINDS, kind) ? KINDS[kind as ArtifactKind] : KINDS.text);

/** The page of an artifact. */
export const artifactPath = (id: number): string => `/memory?tab=artifacts&artifact=${id}`;

/** Every query about artifacts starts with this key. */
export const ARTIFACTS_KEY = 'artifacts';
export const artifactQueryKey = (id: number) => [ARTIFACTS_KEY, id] as const;
export const artifactVersionQueryKey = (id: number, number: number) => [ARTIFACTS_KEY, id, 'version', number] as const;
export const artifactListQueryKey = (text: string) => [ARTIFACTS_KEY, 'list', text] as const;
