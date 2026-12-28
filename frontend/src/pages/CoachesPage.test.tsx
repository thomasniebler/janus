import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import type { AxiosResponse } from 'axios';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { connectionsApi } from '../connectionsApi';
import { coachesApi, type Coach } from '../lib/coachesApi';
import { coachOverview, guitarCoach, runningCoach, shortenedCoach, sheetPreview } from '../test/coachFixtures';
import CoachesPage from './CoachesPage';

const response = <T,>(data: T) => ({ data }) as AxiosResponse<T>;

const show = (coaches: Coach[], driveAllowed = true, googleConnected = true) => {
  vi.spyOn(coachesApi, 'list').mockResolvedValue(response({ coaches, google_connected: googleConnected, drive_allowed: driveAllowed }));
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <CoachesPage />
    </QueryClientProvider>
  );
  return userEvent.setup();
};

describe('CoachesPage', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('reports a shorter unit with a few taps and shows the coach that comes back', async () => {
    const report = vi.spyOn(coachesApi, 'report').mockResolvedValue(response({ ...runningCoach, question: null }));
    const user = show([runningCoach]);

    const card = await screen.findByRole('region', { name: 'Running' });
    expect(within(card).getByRole('heading', { name: 'How did it go today?' })).toBeInTheDocument();
    const save = within(card).getByRole('button', { name: 'Save' });
    expect(save).toBeDisabled();

    await user.click(within(card).getByRole('radio', { name: 'Shorter' }));
    expect(within(card).getByLabelText('How much (min)')).toHaveValue('30');
    await user.click(within(card).getByRole('radio', { name: 'Hard' }));
    await user.click(within(card).getByRole('radio', { name: 'Yes, new' }));
    await user.click(save);

    await waitFor(() => expect(within(card).queryByRole('heading', { name: 'How did it go today?' })).not.toBeInTheDocument());
    expect(report).toHaveBeenCalledWith(1, '2027-03-04', { result: 'shorter', actual: 30, effort: 'hard', complaints: true, sleep: undefined, stress: undefined });
    expect(coachesApi.list).toHaveBeenCalledTimes(1);
  });

  it('does not send a feeling for a unit that was not done, and refuses an empty amount', async () => {
    const report = vi.spyOn(coachesApi, 'report').mockRejectedValue(new Error('offline'));
    const user = show([runningCoach]);

    await user.click(await screen.findByRole('radio', { name: 'Shorter' }));
    await user.click(screen.getByRole('radio', { name: 'Easy' }));
    await user.clear(screen.getByLabelText('How much (min)'));
    expect(screen.getByRole('button', { name: 'Save' })).toBeDisabled();
    await user.click(screen.getByRole('radio', { name: 'Not done' }));
    await user.click(screen.getByRole('button', { name: 'Save' }));

    expect(report.mock.calls[0][2]).toMatchObject({ result: 'dropped', effort: undefined, actual: undefined });
    expect(await screen.findByRole('alert')).toHaveTextContent('That did not work. Please try again.');
  });

  it('asks only about sleep and stress when nothing was planned on the last day', async () => {
    const report = vi.spyOn(coachesApi, 'report').mockResolvedValue(response(runningCoach));
    const user = show([{ ...runningCoach, question: { id: 1, day: '2027-03-07', kind: 'week', planned: null } }]);

    await user.click(within(await screen.findByRole('group', { name: 'Sleep this week' })).getByRole('radio', { name: 'Bad' }));
    expect(screen.queryByRole('group', { name: 'New complaints?' })).not.toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Save' }));
    await waitFor(() => expect(report.mock.calls[0][2]).toMatchObject({ result: undefined, sleep: 'bad' }));
  });

  it('skips a question without a report', async () => {
    const skip = vi.spyOn(coachesApi, 'skip').mockResolvedValue(response({ ...runningCoach, question: null }));
    const user = show([runningCoach]);
    await user.click(await screen.findByRole('button', { name: 'Skip' }));
    await waitFor(() => expect(skip).toHaveBeenCalledWith(1));
    expect(await screen.findByRole('button', { name: 'Report today' })).toBeInTheDocument();
  });

  it('says how to go on after complaints with one tap', async () => {
    const hold = vi.spyOn(coachesApi, 'answerHold').mockResolvedValue(response({ ...runningCoach, question: null }));
    const user = show([{ ...runningCoach, question: null, on_hold_since: '2027-03-02' }]);
    expect(await screen.findByRole('heading', { name: 'Are the complaints gone?' })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Skip' })).not.toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Gone, but keep it short' }));
    await waitFor(() => expect(hold).toHaveBeenCalledWith(1, true, false));
  });

  it('explains a yellow week and takes one shortening back', async () => {
    const undo = vi.spyOn(coachesApi, 'undo').mockResolvedValue(response(runningCoach));
    const user = show([shortenedCoach]);

    const verdict = await screen.findByRole('region', { name: 'Weekly verdict' });
    expect(verdict).toHaveTextContent('A bit easier');
    expect(verdict).toHaveTextContent('Because much less was done than planned. I shortened the next week by about 20 %.');
    await user.click(screen.getByRole('button', { name: /Undo the shortening of .*14/ }));
    await waitFor(() => expect(undo).toHaveBeenCalledWith(1, 22));
  });

  it('offers to shorten when it may not do so alone, and undoes a lower number of units', async () => {
    const suggested = { ...shortenedCoach, reviews: [{ ...shortenedCoach.reviews[0], cut_status: 'suggested' as const }] };
    const apply = vi.spyOn(coachesApi, 'applyReview').mockResolvedValue(response(shortenedCoach));
    const undo = vi.spyOn(coachesApi, 'undo').mockResolvedValue(response(guitarCoach));
    const user = show([suggested, guitarCoach]);
    await user.click(await screen.findByRole('button', { name: 'Shorten next week' }));
    await waitFor(() => expect(apply).toHaveBeenCalledWith(1, 6));
    await user.click(screen.getByRole('button', { name: 'Undo the shortening of this week' }));
    await waitFor(() => expect(undo).toHaveBeenCalledWith(2, 31));
  });

  it('reports today without being asked and closes the form afterwards', async () => {
    const report = vi.spyOn(coachesApi, 'report').mockResolvedValue(response(guitarCoach));
    const user = show([guitarCoach]);
    await user.click(await screen.findByRole('button', { name: 'Report today' }));
    await user.click(screen.getByRole('radio', { name: 'As planned' }));
    await user.click(screen.getByRole('button', { name: 'Save' }));
    await waitFor(() => expect(screen.getByRole('button', { name: 'Report today' })).toBeInTheDocument());
    expect(report).toHaveBeenCalledWith(2, '2027-03-04', expect.objectContaining({ result: 'as_planned' }));
  });

  it('pauses, saves settings and deletes only after a confirmation', async () => {
    const update = vi.spyOn(coachesApi, 'update').mockResolvedValue(response(guitarCoach));
    const remove = vi.spyOn(coachesApi, 'remove').mockResolvedValue({} as never);
    const user = show([guitarCoach]);
    await user.click(await screen.findByRole('button', { name: 'Pause' }));
    await waitFor(() => expect(update).toHaveBeenCalledWith(2, { status: 'paused' }));

    await user.click(screen.getByText('Settings and limits'));
    await user.clear(screen.getByLabelText('Goal'));
    await user.clear(screen.getByLabelText('Units per week'));
    await user.type(screen.getByLabelText('Units per week'), '4');
    await user.click(screen.getByRole('button', { name: 'Save settings' }));
    await waitFor(() => expect(update).toHaveBeenLastCalledWith(2, expect.objectContaining({ goal: null, weekly_units: 4 })));

    await user.click(screen.getByRole('button', { name: 'Delete coach' }));
    expect(remove).not.toHaveBeenCalled();
    await user.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Delete coach' }));
    await waitFor(() => expect(remove).toHaveBeenCalledWith(2));
  });

  it('starts a coach on a sheet found by name', async () => {
    const search = vi.spyOn(coachesApi, 'searchSheets').mockResolvedValue(response([{ id: 'example', name: 'Running 2027', modified_at: null }]));
    const previewSheet = vi.spyOn(coachesApi, 'previewSheet').mockResolvedValue(response(sheetPreview));
    const create = vi.spyOn(coachesApi, 'create').mockResolvedValue(response(runningCoach));
    const user = show([]);

    await user.click(await screen.findByRole('button', { name: 'New coach' }));
    expect(screen.queryByRole('button', { name: 'Start coach' })).not.toBeInTheDocument();
    await user.type(screen.getByLabelText('Name or link of the sheet'), 'running{Enter}');
    await user.click(await screen.findByRole('button', { name: /Running 2027/ }));
    expect(search).toHaveBeenCalledWith('running');
    expect(previewSheet).toHaveBeenCalledWith('example', undefined);

    expect(await screen.findByText(/I found 53 weeks/)).toBeInTheDocument();
    await user.selectOptions(screen.getByLabelText('Write feedback into'), 'No column');
    await user.type(screen.getByLabelText('What is the coach for?'), 'Running');
    await user.click(screen.getByRole('button', { name: 'Start coach' }));

    await waitFor(() => expect(create).toHaveBeenCalled());
    expect(create.mock.calls[0][0]).toMatchObject({ name: 'Running', source: 'sheet', sheet_id: 'example', sheet_tab: 'Year', sheet_columns: { actual: 'N', feedback: null } });
    expect(create.mock.calls[0][0].weekly_units).toBeUndefined();
  });

  it('opens a pasted link directly and says why a tab holds no plan', async () => {
    const previewSheet = vi.spyOn(coachesApi, 'previewSheet').mockResolvedValue(response({ ...sheetPreview, columns: null, error: 'No plan here.' }));
    const user = show([]);
    await user.click(await screen.findByRole('button', { name: 'New coach' }));
    await user.type(screen.getByLabelText('Name or link of the sheet'), 'https://docs.google.com/spreadsheets/d/abc/edit');
    await user.click(screen.getByRole('button', { name: 'Find' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('No plan here.');
    expect(previewSheet).toHaveBeenCalledWith('https://docs.google.com/spreadsheets/d/abc/edit', undefined);
    expect(screen.queryByRole('button', { name: 'Start coach' })).not.toBeInTheDocument();
  });

  it('asks for Google Drive first, while a coach without a sheet needs nothing', async () => {
    const allow = vi.spyOn(connectionsApi, 'getFilesAuthUrl').mockRejectedValue(new Error('stop before leaving the page'));
    const create = vi.spyOn(coachesApi, 'create').mockRejectedValue(new Error('refused'));
    const user = show([], false);
    await user.click(await screen.findByRole('button', { name: 'New coach' }));
    await user.click(screen.getByRole('button', { name: 'Allow Google Drive' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Could not ask Google for access to Drive.');
    expect(allow).toHaveBeenCalledWith('google');

    await user.click(screen.getByRole('radio', { name: 'So many times a week' }));
    await user.type(screen.getByLabelText('What is the coach for?'), 'Guitar');
    await user.click(screen.getByRole('button', { name: 'Start coach' }));
    await waitFor(() => expect(create.mock.calls[0][0]).toMatchObject({ source: 'weekly', weekly_units: 3, unit_amount: 20 }));
    expect(await screen.findByText(/did not work|could not be/i)).toBeInTheDocument();
  });

  it('offers no Google Sheet without a connected Google account', async () => {
    const create = vi.spyOn(coachesApi, 'create').mockRejectedValue(new Error('refused'));
    const user = show([], false, false);
    await user.click(await screen.findByRole('button', { name: 'New coach' }));
    expect(screen.queryByText(/Google/)).not.toBeInTheDocument();
    expect(screen.queryByRole('radio', { name: 'From a Google Sheet' })).not.toBeInTheDocument();

    await user.type(screen.getByLabelText('What is the coach for?'), 'Guitar');
    await user.click(screen.getByRole('button', { name: 'Start coach' }));
    await waitFor(() => expect(create.mock.calls[0][0]).toMatchObject({ source: 'weekly' }));
  });

  it('says when the coaches could not be loaded', async () => {
    show(coachOverview.coaches);
    vi.spyOn(coachesApi, 'list').mockRejectedValue(new Error('down'));
    render(
      <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
        <CoachesPage />
      </QueryClientProvider>
    );
    expect(await screen.findByRole('alert')).toHaveTextContent('Your coaches could not be loaded.');
  });
});
