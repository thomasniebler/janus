import api from './httpClient';
import { parseResponse } from './apiValidation';
import { userSchema } from './schemas';

/** The first steps are over, finished or skipped; answers the account without the flag. */
export const finishFirstRun = async () => (await parseResponse(userSchema)(api.post('/api/first-run/done'))).data;
