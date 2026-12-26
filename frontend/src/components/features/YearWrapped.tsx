import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { ChevronLeft, ChevronRight, PartyPopper } from 'lucide-react';
import { formatServerDate } from '../../lib/serverTime';
import { buildTopicDetailPath } from '../../lib/topicNavigation';
import { yearReviewApi, type YearWrappedStory } from '../../lib/yearReviewApi';
import { monthName, plural, weekdayName } from '../../lib/yearReviewFormat';
import { Button } from '../ui/Button';
import { Card } from '../ui/Card';
import { JanusMark } from '../ui/JanusMark';
import { Modal } from '../ui/Modal';

const MUTED = 'text-gray-500 dark:text-gray-400';

const Eyebrow: React.FC<{ children: React.ReactNode }> = ({ children }) => (
  <p className="text-xs font-bold uppercase tracking-[0.2em] text-primary">{children}</p>
);

const CoverSlide: React.FC<{ story: YearWrappedStory }> = ({ story }) => (
  <>
    <JanusMark size={72} />
    <Eyebrow>Your {story.year} with Janus</Eyebrow>
    <p className="text-4xl font-black leading-tight">{story.headline ?? `That was ${story.year}`}</p>
    {story.opening && <p className="text-lg">{story.opening}</p>}
    {story.error && (
      <p role="status" className={`text-sm ${MUTED}`}>Only the numbers this time. {story.error}</p>
    )}
  </>
);

const NumbersSlide: React.FC<{ story: YearWrappedStory }> = ({ story: { totals } }) => {
  const numbers = [
    ['emails sorted', totals.mail],
    ['tasks done', totals.tasks_done],
    ['events', totals.events],
    ['chats with Janus', totals.conversations],
    ['new topics', totals.new_topics],
    ['things remembered', totals.new_facts],
  ] as const;
  return (
    <>
      <Eyebrow>The numbers</Eyebrow>
      <dl className="grid grid-cols-2 gap-x-6 gap-y-5">
        {numbers.map(([label, value]) => (
          <div key={label} className="flex flex-col-reverse justify-end">
            <dt className={`text-sm ${MUTED}`}>{label}</dt>
            <dd className="text-4xl font-black tabular-nums">{value.toLocaleString()}</dd>
          </div>
        ))}
      </dl>
    </>
  );
};

const RhythmSlide: React.FC<{ story: YearWrappedStory }> = ({ story: { stats } }) => {
  const max = Math.max(1, ...stats.months);
  return (
    <>
      <Eyebrow>Your rhythm</Eyebrow>
      {stats.busiest_month !== null && (
        <p className="text-3xl font-black leading-tight">{monthName(stats.busiest_month, 'long')} was your busiest month</p>
      )}
      <ol className="flex h-28 w-full items-end gap-1" aria-label="Emails, finished tasks and events per month">
        {stats.months.map((count, index) => (
          <li key={index} className="flex h-full flex-1 flex-col items-center justify-end gap-1">
            <span className="sr-only">{`${monthName(index + 1, 'long')}: ${count}`}</span>
            <span
              aria-hidden="true"
              className={`w-full rounded-t bg-primary uiv2:rounded-none uiv3:rounded-none ${index + 1 === stats.busiest_month ? '' : 'opacity-30'}`}
              style={{ height: `${(count / max) * 100}%` }}
            />
            <span aria-hidden="true" className={`text-[10px] ${MUTED}`}>{monthName(index + 1, 'narrow')}</span>
          </li>
        ))}
      </ol>
      <ul className="space-y-1.5">
        {stats.busiest_day && (
          <li>
            Fullest day: <strong>{formatServerDate(stats.busiest_day, { day: 'numeric', month: 'long' })}</strong> with{' '}
            {plural(stats.busiest_day_count, 'item')}
          </li>
        )}
        {stats.task_weekday !== null && (
          <li>Most tasks got done on a <strong>{weekdayName(stats.task_weekday)}</strong></li>
        )}
        {stats.task_streak > 1 && <li>Longest streak: <strong>{stats.task_streak} days</strong> in a row with a finished task</li>}
      </ul>
    </>
  );
};

interface TopicSlideProps {
  topic: YearWrappedStory['topics'][number];
  position: string;
  onLeave: () => void;
}

const TopicSlide: React.FC<TopicSlideProps> = ({ topic, position, onLeave }) => (
  <>
    <Eyebrow>Noteworthy topic {position}</Eyebrow>
    <p className="break-words text-4xl font-black leading-tight">{topic.title}</p>
    {topic.line && <p className="text-lg">{topic.line}</p>}
    <p className={`text-sm ${MUTED}`}>
      {plural(topic.total, 'moment')}, busiest in {monthName(topic.peak_month, 'long')}
    </p>
    <Link to={buildTopicDetailPath(topic.topic_id)} onClick={onLeave} className="text-sm font-bold text-primary hover:underline">
      Open topic
    </Link>
  </>
);

const ClosingSlide: React.FC<{ story: YearWrappedStory }> = ({ story }) => (
  <>
    <JanusMark size={56} />
    <p className="text-3xl font-black leading-tight">{story.closing ?? `That was ${story.year}.`}</p>
    {story.topics.length > 0 && (
      <ol className="list-inside list-decimal space-y-1" aria-label="Noteworthy topics">
        {story.topics.map((topic) => <li key={topic.topic_id}>{topic.title}</li>)}
      </ol>
    )}
    {!story.error && <p className={`text-xs ${MUTED}`}>Words by {story.model}, numbers by Janus.</p>}
  </>
);

/** The story, one slide at a time; the arrow keys work as well as the buttons. */
const Story: React.FC<{ story: YearWrappedStory; onClose: () => void }> = ({ story, onClose }) => {
  const [index, setIndex] = useState(0);
  const slides = [
    <CoverSlide key="cover" story={story} />,
    <NumbersSlide key="numbers" story={story} />,
    <RhythmSlide key="rhythm" story={story} />,
    ...story.topics.map((topic, at) => (
      <TopicSlide key={topic.topic_id} topic={topic} position={`${at + 1} of ${story.topics.length}`} onLeave={onClose} />
    )),
    <ClosingSlide key="closing" story={story} />,
  ];
  const last = slides.length - 1;

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'ArrowRight') setIndex((at) => Math.min(last, at + 1));
      if (event.key === 'ArrowLeft') setIndex((at) => Math.max(0, at - 1));
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [last]);

  return (
    <div className="space-y-6">
      <div className="flex gap-1" aria-hidden="true">
        {slides.map((slide, at) => (
          <span key={slide.key} className={`h-1 flex-1 rounded-full bg-primary ${at <= index ? '' : 'opacity-25'}`} />
        ))}
      </div>
      <section
        key={index}
        aria-live="polite"
        aria-label={`Slide ${index + 1} of ${slides.length}`}
        className="flex min-h-[22rem] flex-col items-start justify-center gap-4 animate-in fade-in duration-300 motion-reduce:animate-none"
      >
        {slides[index]}
      </section>
      <div className="flex items-center justify-between">
        <Button variant="ghost" size="sm" icon={<ChevronLeft size={16} />} disabled={index === 0} onClick={() => setIndex(index - 1)}>
          Back
        </Button>
        {/* One button throughout, so keyboard focus stays put from the first slide to the last. */}
        <Button size="sm" autoFocus onClick={() => (index === last ? onClose() : setIndex(index + 1))}>
          {index === last ? 'Done' : 'Next'}
          {index !== last && <ChevronRight size={16} />}
        </Button>
      </div>
    </div>
  );
};

/** Year in Review → "Wrap up": a story about the year, written by the chat model when asked for. */
export const YearWrapped: React.FC<{ year: number; timezone: string }> = ({ year, timezone }) => {
  const [open, setOpen] = useState(false);
  // Never runs on its own; the answer is kept until the page is reloaded, because each run costs a model call.
  const { data, isError, isFetching, refetch } = useQuery({
    queryKey: ['year-wrapped', year, timezone],
    queryFn: async () => (await yearReviewApi.wrap(year, timezone)).data,
    enabled: false,
    retry: false,
    staleTime: Infinity,
    gcTime: Infinity,
  });
  const write = async () => {
    const result = await refetch();
    if (result.isSuccess) setOpen(true);
  };

  return (
    <Card className="flex flex-wrap items-center justify-between gap-4 p-5">
      <div className="min-w-0 flex-1 basis-64">
        <h3 className="flex items-center gap-2 font-bold">
          <PartyPopper size={18} className="text-primary" /> {year} wrapped
        </h3>
        <p className={`mt-1 text-sm ${MUTED}`}>
          Your year as a little story, just for fun. Your chat model writes it and gets topic names, mail subjects and
          counts for that.
        </p>
        {isError && !isFetching && (
          <p role="alert" className="mt-2 text-sm text-red-500">The story could not be created. Please try again.</p>
        )}
      </div>
      <div className="flex gap-2">
        {data && <Button onClick={() => setOpen(true)} disabled={isFetching}>Open story</Button>}
        <Button variant={data ? 'ghost' : 'primary'} isLoading={isFetching} onClick={() => void write()}>
          {isFetching ? 'Writing…' : data ? 'Write again' : `Wrap up ${year}`}
        </Button>
      </div>
      {data && (
        <Modal isOpen={open} onClose={() => setOpen(false)} title={`${year} wrapped`} className="max-w-lg">
          <Story story={data} onClose={() => setOpen(false)} />
        </Modal>
      )}
    </Card>
  );
};
