import { useInfiniteQuery } from '@tanstack/react-query';
import { useEffect, useState } from 'react';
import api from '../api';
import type { KnowledgeFlaggedPage } from '../types';
import { knowledgeFlaggedPageSchema } from './knowledgeSchemas';
import { parseResponse, type Parsed } from './apiValidation';

/** Flagged passages to find before the check pauses for the user. */
const FOUND_PER_STEP = 20;

export const knowledgeFlaggedApi = {
  /** Checks one batch of passages below chunk id `before`, newest first. */
  list: (before: number | null): Parsed<KnowledgeFlaggedPage> =>
    parseResponse(knowledgeFlaggedPageSchema)(api.get('/api/knowledge/flagged', { params: { before: before ?? undefined } })),
};

/** Checks the user's passages batch by batch, once asked, until there is enough to look at or nothing is left. */
export const useFlaggedPassages = () => {
  const [target, setTarget] = useState(0);
  const { data, isFetching, isError, hasNextPage, fetchNextPage } = useInfiniteQuery({
    queryKey: ['knowledge-flagged'],
    queryFn: async ({ pageParam }) => (await knowledgeFlaggedApi.list(pageParam)).data,
    initialPageParam: null as number | null,
    getNextPageParam: (page) => page.next_before,
    enabled: target > 0,
    staleTime: Infinity,
    gcTime: 0,
  });

  const pages = data?.pages ?? [];
  const passages = pages.flatMap((page) => page.passages);
  const found = passages.length;
  const started = target > 0;

  useEffect(() => {
    if (hasNextPage && !isFetching && !isError && found < target) void fetchNextPage();
  }, [target, hasNextPage, isFetching, isError, found, fetchNextPage]);

  return {
    passages,
    checked: pages.reduce((sum, page) => sum + page.checked, 0),
    total: pages[0]?.total ?? 0,
    started,
    loaded: pages.length > 0,
    isError,
    /** Whether the user can ask for a check: before the first, after a failure, or with older passages left. */
    canCheck: !started || isError || (hasNextPage && !isFetching),
    check: () => {
      setTarget(found + FOUND_PER_STEP);
      if (isError) void fetchNextPage();
    },
  };
};
