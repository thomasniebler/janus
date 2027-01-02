import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import type { AxiosResponse } from 'axios';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { connectionsApi } from '../connectionsApi';
import { ChatSessionContext } from '../contexts/chatSession';
import { coachesApi, type Coach } from '../lib/coachesApi';
import { chatSession } from '../test/chatFixtures';
import { coachOverview, emptyPreview, guitarCoach, measuredSleep, offeredCoach, practiceCoach, runningCoach, sheetFiles, shortenedCoach, sheetPreview, watchCoach } from '../test/coachFixtures';
import CoachesPage from './CoachesPage';

const response = <T,>(data: T) => ({ data }) as AxiosResponse<T>;

const sendText = vi.fn<(text: string) => boolean>();

const renderPage = (path = '/coaches') =>
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <ChatSessionContext.Provider value={chatSession({ sendText })}>
        <MemoryRouter initialEntries={[path]}>
          <Routes>
            <Route path="/coaches" element={<CoachesPage />} />
            <Route path="/chat" element={<p>The chat</p>} />
          </Routes>
        </MemoryRouter>
      </ChatSessionContext.Provider>
    </QueryClientProvider>
  );

const show = (coaches: Coach[], driveAllowed = true, googleConnected = true) => {
  vi.spyOn(coachesApi, 'list').mockResolvedValue(response({ coaches, google_connected: googleConnected, drive_allowed: driveAllowed }));
  renderPage();
  return userEvent.setup();
};

describe('CoachesPage', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    sendText.mockReset().mockReturnValue(true);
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
    const user = show([{ ...runningCoach, question: { id: 1, day: '2027-03-07', kind: 'week', planned: null, watch: null, sleep: null } }]);

    await user.click(within(await screen.findByRole('group', { name: 'Sleep this week' })).getByRole('radio', { name: 'Bad' }));
    expect(screen.queryByRole('group', { name: 'New complaints?' })).not.toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Save' }));
    await waitFor(() => expect(report.mock.calls[0][2]).toMatchObject({ result: undefined, sleep: 'bad' }));
  });

  it('asks a kind of coach only what its definition names, in the question and in the settings', async () => {
    const report = vi.spyOn(coachesApi, 'report').mockResolvedValue(response(practiceCoach));
    const user = show([practiceCoach]);

    await user.click(await screen.findByRole('radio', { name: /As planned/ }));
    expect(screen.queryByRole('group', { name: 'How did it feel?' })).not.toBeInTheDocument();
    expect(screen.queryByRole('group', { name: 'New complaints?' })).not.toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Save' }));
    await waitFor(() => expect(report.mock.calls[0][2]).toMatchObject({ result: 'as_planned', complaints: false }));

    await user.click(screen.getByText('Settings and limits'));
    expect(screen.getByLabelText('Yellow when less than … % was done')).toBeInTheDocument();
    expect(screen.queryByLabelText('Yellow after more than … hard units')).not.toBeInTheDocument();
    expect(screen.queryByLabelText('Red shortens the next week by … %')).not.toBeInTheDocument();
    expect(screen.queryByRole('checkbox', { name: /Shorten the next week/ })).not.toBeInTheDocument();
  });

  it('closes the week of a coach that asks nothing about it with a plain Save', async () => {
    const report = vi.spyOn(coachesApi, 'report').mockResolvedValue(response(practiceCoach));
    const user = show([{ ...practiceCoach, question: { id: 1, day: '2027-03-07', kind: 'week', planned: null, watch: null, sleep: null } }]);

    await user.click(await screen.findByRole('button', { name: 'Save' }));

    expect(screen.queryByRole('group', { name: 'Stress this week' })).not.toBeInTheDocument();
    await waitFor(() => expect(report.mock.calls[0][2]).toMatchObject({ result: undefined }));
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

  it('asks only how a recorded run felt', async () => {
    const report = vi.spyOn(coachesApi, 'report').mockResolvedValue(response({ ...watchCoach, question: null }));
    const user = show([watchCoach]);
    const question = await screen.findByRole('region', { name: 'Question' });
    expect(within(question).getByRole('heading', { name: 'How did it feel?' })).toBeInTheDocument();
    expect(question).toHaveTextContent('47 min, 6.8 km, pulse 148Planned: 45 min · from Polar, 18:12');
    expect(within(question).getByRole('button', { name: 'Save' })).toBeDisabled();
    await user.click(within(question).getByRole('radio', { name: 'Medium' }));
    await user.click(within(question).getByRole('button', { name: 'Save' }));
    await waitFor(() => expect(report).toHaveBeenCalledWith(1, '2027-03-04', { effort: 'medium', complaints: false, sleep: undefined, stress: undefined }));
    // The week shows where the numbers come from, and today can still get its feeling.
    expect(screen.getByText('42 min done, 6.1 km, pulse 144, medium · Polar')).toBeInTheDocument();
    await user.click(await screen.findByRole('button', { name: 'Say how it felt' }));
    expect(screen.getByRole('button', { name: 'Wrong run' })).toBeInTheDocument();
  });

  it('takes a wrong run back', async () => {
    const refuse = vi.spyOn(coachesApi, 'refuseRun').mockResolvedValue(response(runningCoach));
    const user = show([watchCoach]);
    await user.click(await screen.findByRole('button', { name: 'Wrong run' }));
    await waitFor(() => expect(refuse).toHaveBeenCalledWith(1, '2027-03-04'));
    expect(await screen.findByRole('heading', { name: 'How did it go today?' })).toBeInTheDocument();
  });

  it('asks for stress but not for sleep when the nights are known', async () => {
    const report = vi.spyOn(coachesApi, 'report').mockResolvedValue(response(watchCoach));
    const user = show([{ ...watchCoach, question: { id: 1, day: '2027-03-07', kind: 'week', planned: null, watch: null, sleep: measuredSleep } }]);
    expect(await screen.findByText('Sleep this week: good')).toBeInTheDocument();
    expect(screen.getByText('7 h 5 min a night, score 78, pulse 52 · from Polar')).toBeInTheDocument();
    expect(screen.queryByRole('group', { name: 'Sleep this week' })).not.toBeInTheDocument();
    await user.click(within(screen.getByRole('group', { name: 'Stress this week' })).getByRole('radio', { name: 'Low' }));
    await user.click(screen.getByRole('button', { name: 'Save' }));
    await waitFor(() => expect(report.mock.calls[0][2]).toMatchObject({ sleep: undefined, stress: 'low' }));
  });

  it('remembers a No to the watch and still offers it in the settings', async () => {
    const off = { ...offeredCoach, watch: { ...offeredCoach.watch, state: 'off' } } as Coach;
    const choose = vi.spyOn(coachesApi, 'chooseWatch').mockResolvedValue(response(off));
    const connect = vi.spyOn(coachesApi, 'polarAuthUrl').mockRejectedValue(new Error('offline'));
    const user = show([offeredCoach]);
    expect(await screen.findByRole('heading', { name: 'Do you run with a Polar watch?' })).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'No' }));
    await waitFor(() => expect(choose).toHaveBeenCalledWith(1, []));
    await waitFor(() => expect(screen.queryByRole('heading', { name: 'Do you run with a Polar watch?' })).not.toBeInTheDocument());
    await user.click(screen.getByText('Settings and limits'));
    await user.click(screen.getByRole('button', { name: 'Connect Polar' }));
    await waitFor(() => expect(connect).toHaveBeenCalledWith(1));
    expect(await screen.findByRole('alert')).toBeInTheDocument();
  });

  it('uses a watch that another coach has connected without a second sign-in', async () => {
    const choose = vi.spyOn(coachesApi, 'chooseWatch').mockResolvedValue(response(watchCoach));
    const user = show([{ ...offeredCoach, watch: { ...offeredCoach.watch, connected: true } } as Coach]);
    await user.click(await screen.findByRole('button', { name: 'Connect Polar' }));
    await waitFor(() => expect(choose).toHaveBeenCalledWith(1, ['running', 'trail_running']));
  });

  it('changes the sports that count, and disconnects', async () => {
    const choose = vi.spyOn(coachesApi, 'chooseWatch').mockResolvedValue(response(watchCoach));
    const user = show([watchCoach]);
    const polar = await screen.findByRole('region', { name: 'Polar' });
    expect(polar).toHaveTextContent('Connected. Last run: today, 18:12.');
    await user.click(within(polar).getByRole('button', { name: 'Change sports' }));
    await user.click(within(polar).getByRole('checkbox', { name: 'Trail running' }));
    await user.click(within(polar).getByRole('checkbox', { name: 'Cycling' }));
    await user.click(within(polar).getByRole('button', { name: 'Save sports' }));
    await waitFor(() => expect(choose).toHaveBeenCalledWith(1, ['running', 'cycling']));
    await user.click(await within(polar).findByRole('button', { name: 'Disconnect' }));
    await waitFor(() => expect(choose).toHaveBeenLastCalledWith(1, []));
  });

  it('offers to connect again when Polar refuses, and says how a sign-in ended', async () => {
    const refused = { ...watchCoach, watch: { ...watchCoach.watch, last_run_day: null, sync_error: 'Polar no longer lets Janus in.' } } as Coach;
    vi.spyOn(coachesApi, 'list').mockResolvedValue(response({ coaches: [refused], google_connected: true, drive_allowed: true }));
    renderPage('/coaches?polar=denied');
    expect(await screen.findByText('Polar is not connected, because you did not allow it.')).toBeInTheDocument();
    expect(await screen.findByText(/Polar no longer lets Janus in/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Connect again' })).toBeInTheDocument();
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

  it('lists the latest sheets at once, says which hold a plan, and starts a coach on one', async () => {
    const search = vi.spyOn(coachesApi, 'searchSheets').mockResolvedValue(response(sheetFiles));
    const previewSheet = vi.spyOn(coachesApi, 'previewSheet').mockImplementation(async (file) => response(file === 'example' ? sheetPreview : emptyPreview));
    const create = vi.spyOn(coachesApi, 'create').mockResolvedValue(response(runningCoach));
    const user = show([]);

    await user.click(await screen.findByRole('button', { name: 'New coach' }));
    expect(screen.queryByRole('button', { name: 'Start coach' })).not.toBeInTheDocument();
    expect(await screen.findByRole('button', { name: /Household budget\s*No weekly plan found/ })).toBeInTheDocument();
    await user.click(await screen.findByRole('button', { name: /Running 2027\s*Plan found: 53 weeks/ }));
    expect(search).toHaveBeenCalledWith('');

    expect(await screen.findByText(/I found 53 weeks/)).toHaveTextContent('I will write your reports into “Actual (min)” and “Feedback”.');
    expect(screen.getByRole('list', { name: 'One week of your plan' })).toHaveTextContent('80');
    // What the list already read is not asked for again.
    expect(previewSheet).toHaveBeenCalledTimes(2);
    await user.click(screen.getByText('Change the columns'));
    await user.selectOptions(screen.getByLabelText('Write feedback into'), 'No column');
    await user.click(screen.getByRole('button', { name: 'Running' }));
    await user.click(screen.getByRole('button', { name: 'Start coach' }));

    await waitFor(() => expect(create).toHaveBeenCalled());
    expect(create.mock.calls[0][0]).toMatchObject({ name: 'Running', source: 'sheet', sheet_id: 'example', sheet_tab: 'Year', sheet_columns: { actual: 'N', feedback: null } });
    expect(create.mock.calls[0][0].weekly_units).toBeUndefined();
  });

  it('narrows the list while typing and says when nothing fits', async () => {
    const search = vi.spyOn(coachesApi, 'searchSheets').mockImplementation(async (text) => response(text ? [] : sheetFiles));
    vi.spyOn(coachesApi, 'previewSheet').mockRejectedValue(new Error('busy'));
    const user = show([]);
    await user.click(await screen.findByRole('button', { name: 'New coach' }));
    // A sheet that could not be looked into is still offered.
    expect(await screen.findByRole('button', { name: /Household budget/ })).toBeEnabled();
    await user.type(screen.getByLabelText('Choose your sheet'), 'swim');
    expect(await screen.findByText('No sheet found for “swim”.')).toBeInTheDocument();
    expect(search.mock.calls.map(([text]) => text)).toEqual(['', 'swim']);
  });

  it('says when the sheets could not be loaded', async () => {
    vi.spyOn(coachesApi, 'searchSheets').mockRejectedValue(new Error('down'));
    const user = show([]);
    await user.click(await screen.findByRole('button', { name: 'New coach' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Your sheets could not be loaded.');
  });

  it('opens a pasted link directly, says why a tab holds no plan, and goes back to the list', async () => {
    vi.spyOn(coachesApi, 'searchSheets').mockResolvedValue(response([]));
    const previewSheet = vi.spyOn(coachesApi, 'previewSheet').mockResolvedValue(response({ ...emptyPreview, error: 'No plan here.' }));
    const user = show([]);
    await user.click(await screen.findByRole('button', { name: 'New coach' }));
    expect(await screen.findByText('There is no Google Sheet in your Drive yet.')).toBeInTheDocument();
    await user.type(screen.getByLabelText('Choose your sheet'), 'https://docs.google.com/spreadsheets/d/abc/edit');
    await user.click(screen.getByRole('button', { name: 'Open this link' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('No plan here.');
    expect(previewSheet).toHaveBeenCalledWith('https://docs.google.com/spreadsheets/d/abc/edit', undefined);
    expect(screen.queryByRole('button', { name: 'Start coach' })).not.toBeInTheDocument();
    await user.selectOptions(screen.getByLabelText('Tab'), 'Year');
    expect(previewSheet).toHaveBeenLastCalledWith('budget', 'Year');
    await user.click(screen.getByRole('button', { name: 'Other sheet' }));
    expect(screen.getByLabelText('Choose your sheet')).toBeInTheDocument();
  });

  it('hands the setup to Janus in chat, with what is already typed', async () => {
    const user = show([], false, false);
    await user.click(await screen.findByRole('button', { name: 'New coach' }));
    await user.type(screen.getByLabelText('What is the coach for?'), 'Laufen');
    await user.type(screen.getByLabelText('Goal (optional)'), '10 km im Mai');
    sendText.mockReturnValueOnce(false);
    await user.click(screen.getByRole('button', { name: 'Set it up with Janus' }));
    expect(screen.getByRole('alert')).toHaveTextContent('Too many messages are waiting');
    await user.click(screen.getByRole('button', { name: 'Set it up with Janus' }));
    expect(sendText).toHaveBeenLastCalledWith('Start a coach for me: Laufen, 10 km im Mai');
    expect(await screen.findByText('The chat')).toBeInTheDocument();
  });

  it('asks for Google Drive first, while a coach without a sheet needs nothing', async () => {
    const allow = vi.spyOn(connectionsApi, 'getFilesAuthUrl').mockRejectedValue(new Error('stop before leaving the page'));
    const create = vi.spyOn(coachesApi, 'create').mockRejectedValue(new Error('refused'));
    const user = show([], false);
    await user.click(await screen.findByRole('button', { name: 'New coach' }));
    await user.click(screen.getByRole('button', { name: 'Allow Google Drive' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Could not ask Google for access to Drive.');
    expect(allow).toHaveBeenCalledWith('google');

    await user.click(screen.getByRole('radio', { name: 'A number of times a week' }));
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
    renderPage();
    expect(await screen.findByRole('alert')).toHaveTextContent('Your coaches could not be loaded.');
  });
});
