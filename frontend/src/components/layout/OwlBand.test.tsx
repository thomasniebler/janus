import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { stubMatchMedia } from '../../test/matchMedia';
import { OwlBand } from './OwlBand';

vi.mock('../../api', async (importOriginal) => {
  const { mockApiModule } = await import('../../test/apiMock');
  return mockApiModule(importOriginal);
});

// The owl's mood reads vacation mode. Under `isolate: false`, loading `useVacation` here with the
// real client would leave it bound to that client and break Vacation.test.tsx.
vi.mock('../../lib/vacationApi', async (importOriginal) => {
  const { mockApiModule } = await import('../../test/apiMock');
  return mockApiModule(importOriginal);
});

const renderBand = (place?: 'bar' | 'page') => {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false, enabled: false } } });
  render(
    <QueryClientProvider client={queryClient}>
      <OwlBand shell="v2" place={place} />
    </QueryClientProvider>
  );
};

describe('OwlBand', () => {
  afterEach(() => vi.unstubAllGlobals());

  it.each([
    [true, 'bar', 1],
    [true, 'page', 0],
    [false, 'bar', 0],
    [false, 'page', 1],
    [false, undefined, 1],
  ] as const)('stands in one place only (wide %s, %s)', (isWide, place, count) => {
    stubMatchMedia(isWide);
    renderBand(place);
    expect(screen.queryAllByTestId('owl-band')).toHaveLength(count);
  });
});
