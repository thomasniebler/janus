import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { stubMatchMedia } from '../../test/matchMedia';
import { OwlBand, OwlInHeader } from './OwlBand';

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

const renderBand = () => {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false, enabled: false } } });
  render(
    <QueryClientProvider client={queryClient}>
      <header>
        <OwlInHeader shell="v2" />
      </header>
      <OwlBand shell="v2" />
    </QueryClientProvider>
  );
};

describe('OwlBand', () => {
  afterEach(() => vi.unstubAllGlobals());

  it.each([
    [true, false],
    [false, true],
  ])('stands in one place only: wide %s, in the header row %s', (isWide, isInHeader) => {
    stubMatchMedia(isWide);
    renderBand();
    const owl = screen.getByTestId('owl-band');
    expect(screen.getByRole('banner').contains(owl)).toBe(isInHeader);
  });
});
