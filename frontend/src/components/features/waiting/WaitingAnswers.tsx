import React from 'react';
import { Link, useNavigate } from 'react-router-dom';

import { useChatSession } from '../../../contexts/chatSession';
import { requestErrorMessage } from '../../../lib/requestErrors';
import type { WaitingItem } from '../../../lib/waitingApi';
import { Button } from '../../ui/Button';
import { CoachQuestionForm } from '../coaches/CoachQuestionForm';
import { useCoaches } from '../coaches/coachQuestions';
import { useAnswerWaiting, type WaitingAnswer } from './useAnswerWaiting';
import { yesNo } from './waitingText';

const LINK_CLASS =
  'inline-flex min-h-11 items-center rounded-xl px-2 text-[15px] underline-offset-4 hover:underline uiv2:rounded-none uiv4:rounded-full uiv4:text-v4-ink-muted uiv5:rounded-lg uiv5:text-v5-muted';
const BUTTON_CLASS = 'min-h-11 px-4 py-2 text-[15px]';
const OTHER_CLASS = `${BUTTON_CLASS} uiv4:bg-v4-surface-strong uiv4:hover:bg-v4-bg`;

interface AnswerProps {
  item: WaitingItem;
  /** The answer on its way. */
  sending: WaitingAnswer | null;
  onAnswer: (answer: WaitingAnswer) => void;
}

const Answer: React.FC<AnswerProps & { answer: WaitingAnswer; look?: 'first' | 'other' | 'quiet'; children: string }> = ({
  sending, onAnswer, answer, look = 'other', children,
}) => {
  const isSending = sending === answer;
  const shared = { type: 'button' as const, disabled: sending !== null, onClick: () => onAnswer(answer) };
  if (look === 'quiet') return <button {...shared} className={`${LINK_CLASS} disabled:opacity-50`}>{children}</button>;
  return (
    <Button {...shared} isLoading={isSending} variant={look === 'first' ? 'primary' : 'secondary'} className={look === 'first' ? BUTTON_CLASS : OTHER_CLASS}>
      {children}
    </Button>
  );
};

const FirstLink: React.FC<{ to: string; children: string }> = ({ to, children }) => (
  <Link
    to={to}
    className="inline-flex min-h-11 items-center rounded-xl bg-primary px-4 text-[15px] font-bold text-white uiv2:rounded-none uiv2:bg-v2-accent uiv2:text-v2-bg uiv4:rounded-full uiv4:bg-v4-ink uiv4:font-semibold uiv4:text-v4-sheet uiv5:rounded-lg"
  >
    {children}
  </Link>
);

/** Has Janus draft the reply in the chat. The mail is named by its id only: its subject is a stranger's text. */
const MailAnswers: React.FC<AnswerProps> = (props) => {
  const { sendText, isBusy } = useChatSession();
  const navigate = useNavigate();
  const write = () => {
    if (sendText(`Please draft a reply to email ${props.item.id}.`)) navigate('/chat');
  };
  return (
    <>
      <Button className={BUTTON_CLASS} disabled={isBusy} title={isBusy ? 'I am still answering in the chat' : undefined} onClick={write}>
        Write a reply
      </Button>
      <Link to={props.item.open_url} className={LINK_CLASS}>Open the mail</Link>
      <Answer {...props} answer="no" look="quiet">Skip</Answer>
    </>
  );
};

const CoachAnswers: React.FC<{ item: WaitingItem }> = ({ item }) => {
  const { data, isError } = useCoaches();
  const coach = data?.coaches.find((candidate) => candidate.question?.id === item.id);
  if (coach) return <CoachQuestionForm coach={coach} />;
  // Without a match it was just answered, and the item is about to go.
  return isError ? <FirstLink to={item.open_url}>Take a look</FirstLink> : null;
};

const Answers: React.FC<AnswerProps> = (props) => {
  const { item } = props;
  switch (item.kind) {
    case 'approval':
    case 'planner_suggestion':
      return (
        <>
          <Answer {...props} answer="yes" look="first">{yesNo(item).yes}</Answer>
          <Answer {...props} answer="no">{yesNo(item).no}</Answer>
          {item.thread && <Link to={item.open_url} className={LINK_CLASS}>{item.thread.is_main ? 'Open the chat' : 'Open the thread'}</Link>}
        </>
      );
    case 'question':
      return (
        <>
          {item.question?.options.map((option, index) => (
            <Answer key={option} {...props} answer={index} look={index === 0 ? 'first' : 'other'}>{option}</Answer>
          ))}
          <Link to={item.open_url} className={LINK_CLASS}>Something else</Link>
          <Answer {...props} answer="no" look="quiet">Skip</Answer>
        </>
      );
    case 'memory_question':
      return (
        <>
          <Answer {...props} answer="yes" look="first">Remember</Answer>
          <Answer {...props} answer="no">Only this once</Answer>
        </>
      );
    case 'memory_check':
      return (
        <>
          <Answer {...props} answer="yes" look="first">Still true</Answer>
          <Answer {...props} answer="no">Forget it</Answer>
          <Link to={item.open_url} className={LINK_CLASS}>Change it</Link>
        </>
      );
    case 'mail':
      return <MailAnswers {...props} />;
    case 'coach_question':
      return <CoachAnswers item={item} />;
    default:
      return (
        <>
          <FirstLink to={item.open_url}>{item.kind === 'conversation' ? 'Read it' : 'Take a look'}</FirstLink>
          {/* What another agent gets to know is decided where the whole answer stands. */}
          {item.kind !== 'peer_question' && (
            <Answer {...props} answer="no" look="quiet">{item.kind === 'conversation' ? 'Skip' : 'No'}</Answer>
          )}
        </>
      );
  }
};

/** The ways to answer one item, right where it stands. `children` join the row of buttons. */
export const WaitingAnswers: React.FC<{ item: WaitingItem; children?: React.ReactNode }> = ({ item, children }) => {
  const { mutate, isPending, variables, error } = useAnswerWaiting();
  return (
    <div className="min-w-0">
      <div className="flex flex-wrap items-center gap-2">
        <Answers item={item} sending={isPending ? variables.answer : null} onAnswer={(answer) => mutate({ item, answer })} />
        {children}
      </div>
      {error && (
        <p role="alert" className="mt-2 text-sm font-medium text-red-600 dark:text-red-400">
          {requestErrorMessage(error, 'That did not work. Please try again.')}
        </p>
      )}
    </div>
  );
};
