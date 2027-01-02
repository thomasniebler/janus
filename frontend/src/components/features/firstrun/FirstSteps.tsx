import React, { useState } from 'react';
import { Check } from 'lucide-react';

import { ErrorBoundary } from '../../ui/ErrorBoundary';
import { AccountManager } from '../AccountManager';
import { ConnectionsConfig } from '../ConnectionsConfig';
import { LLMConfig } from '../LLMConfig';
import { FIRST_QUESTION, FIRST_STEPS, type FirstStepId } from './firstSteps';

interface FirstStepsProps {
  isAdmin: boolean;
  /** Sends the first question to the main chat; false when the chat cannot take it right now. */
  onAsk: (question: string) => boolean;
  /** The path is over: `asked` says whether a question is on its way to the chat. */
  onDone: (asked: boolean) => void;
  isFinishing?: boolean;
  /** The step shown first, counted from 0. */
  startAt?: number;
}

const StepBody: React.FC<{ id: FirstStepId; isAdmin: boolean }> = ({ id, isAdmin }) => {
  if (id === 'model') {
    return isAdmin ? <LLMConfig isAdmin /> : <p>An admin of this Janus chooses the model. You can go on.</p>;
  }
  if (id === 'mailbox') return <AccountManager />;
  if (id === 'calendar') return <ConnectionsConfig />;
  return (
    <p className="rounded-xl border border-gray-200 p-4 text-lg dark:border-gray-700">
      <span className="text-gray-500 dark:text-gray-400">You ask: </span>
      {FIRST_QUESTION}
    </p>
  );
};

/** The guided path after setup: model, mailbox, calendar, then a first answer. Every step can be skipped. */
export const FirstSteps: React.FC<FirstStepsProps> = ({ isAdmin, onAsk, onDone, isFinishing = false, startAt = 0 }) => {
  const [index, setIndex] = useState(startAt);
  const [notSent, setNotSent] = useState(false);
  const step = FIRST_STEPS[index];
  const isLast = index === FIRST_STEPS.length - 1;

  const ask = () => {
    if (onAsk(FIRST_QUESTION)) {
      onDone(true);
    } else {
      setNotSent(true);
    }
  };

  return (
    <section aria-label="First steps" className="space-y-5">
      <ol className="flex flex-wrap gap-2" aria-label="Steps">
        {FIRST_STEPS.map((item, position) => (
          <li key={item.id}>
            <button
              type="button"
              onClick={() => setIndex(position)}
              aria-current={position === index ? 'step' : undefined}
              className={`flex items-center gap-2 rounded-full border px-3 py-1.5 text-sm ${
                position === index
                  ? 'border-primary font-semibold text-primary'
                  : 'border-gray-200 text-gray-600 dark:border-gray-700 dark:text-gray-300'
              }`}
            >
              {position < index ? <Check size={14} aria-hidden /> : <span aria-hidden>{position + 1}</span>}
              {item.title}
            </button>
          </li>
        ))}
      </ol>

      <div className="space-y-4">
        <h2 className="text-xl font-semibold">
          Step {index + 1} of {FIRST_STEPS.length}: {step.title}
        </h2>
        <p className="text-gray-600 dark:text-gray-300">{step.why}</p>
        <ErrorBoundary title="This step crashed. You can skip it.">
          <StepBody id={step.id} isAdmin={isAdmin} />
        </ErrorBoundary>
        {notSent && (
          <p role="alert" className="text-red-600 dark:text-red-400">
            The chat is not connected right now, so the question was not sent. You can ask it in the main chat yourself.
          </p>
        )}
      </div>

      <div className="flex flex-wrap items-center gap-3">
        {index > 0 && (
          <button type="button" onClick={() => setIndex(index - 1)} className="rounded-xl border border-gray-200 px-4 py-2 text-sm dark:border-gray-700">
            Back
          </button>
        )}
        {isLast ? (
          <>
            <button
              type="button"
              onClick={ask}
              disabled={isFinishing}
              className="rounded-xl bg-primary px-4 py-2 text-sm font-bold text-white disabled:opacity-50"
            >
              Ask Janus
            </button>
            <button type="button" onClick={() => onDone(false)} disabled={isFinishing} className="text-sm underline">
              Finish without asking
            </button>
          </>
        ) : (
          <>
            <button
              type="button"
              onClick={() => setIndex(index + 1)}
              className="rounded-xl bg-primary px-4 py-2 text-sm font-bold text-white"
            >
              Next
            </button>
            <button type="button" onClick={() => setIndex(index + 1)} className="text-sm underline">
              Skip this step
            </button>
            <button type="button" onClick={() => onDone(false)} disabled={isFinishing} className="ml-auto text-sm underline">
              Skip all and open the chat
            </button>
          </>
        )}
      </div>
    </section>
  );
};
