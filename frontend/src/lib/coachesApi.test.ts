import { afterEach, describe, expect, it, vi } from 'vitest';
import { coachOverview, practiceCoach, runningCoach } from '../test/coachFixtures';
import { coachesApi, type Coach } from './coachesApi';
import api from './httpClient';

describe('coachesApi', () => {
  afterEach(() => vi.restoreAllMocks());

  it('reads a coach from a server that names no definition as a training coach', async () => {
    const older: Partial<Coach> = { ...runningCoach };
    delete older.definition;
    vi.spyOn(api, 'get').mockResolvedValue({ data: { ...coachOverview, coaches: [older] } });

    const { data } = await coachesApi.list();

    expect(data.coaches[0].definition).toMatchObject({ kind: 'training', asks_effort: true, asks_sleep: true, can_shorten: true });
  });

  it('keeps what another kind of coach asks and may change', async () => {
    vi.spyOn(api, 'get').mockResolvedValue({ data: { ...coachOverview, coaches: [practiceCoach] } });

    const { data } = await coachesApi.list();

    expect(data.coaches[0].definition).toEqual(practiceCoach.definition);
  });
});
