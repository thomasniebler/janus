import * as rt from './lib/runtimeSchemas';
import api from './lib/httpClient';
import { parseResponse } from './lib/apiValidation';
import type { Parsed } from './lib/apiValidation';
import type { RuntimeTrigger } from './types';

/** Trying a run that was given up on once more. */
export const runRetryApi = {
  /** Queues the run again with a fresh attempt budget; a run that is not exhausted answers 409. */
  retry: (triggerId: string): Parsed<RuntimeTrigger> =>
    parseResponse(rt.runtimeTriggerSchema)(api.post(`/api/runtime/tasks/triggers/${encodeURIComponent(triggerId)}/retry`)),
};
