import React from 'react';
import { AlertCircle, ExternalLink, X } from 'lucide-react';

interface SyncProblemProps {
  /** The source that failed, such as "Google Tasks"; put in front unless the message names it. */
  source?: string;
  /** The server's message. A Google Cloud address at its end becomes a link. */
  message: string;
  onDismiss?: () => void;
}

/** Only Google's own console is linked; any other address stays plain text. */
const ENABLE_PAGE = /:\s*(https:\/\/console\.cloud\.google\.com\/\S+)$/;

/** One small line: which source does not sync, why, and where to fix it. */
export const SyncProblem: React.FC<SyncProblemProps> = ({ source, message, onDismiss }) => {
  const enablePage = ENABLE_PAGE.exec(message)?.[1];
  const text = enablePage ? message.replace(ENABLE_PAGE, '.') : message;
  return (
    <div role="alert" className="flex items-start gap-1.5 text-[13px] text-gray-600 dark:text-gray-300">
      <AlertCircle size={14} className="mt-0.5 shrink-0 text-amber-600 dark:text-amber-400" aria-hidden="true" />
      <p className="min-w-0 break-words">
        <span>{source && !text.includes(source) ? `${source}: ${text}` : text}</span>
        {enablePage && (
          <>
            {' '}
            <a
              href={enablePage}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1 whitespace-nowrap font-semibold text-primary underline underline-offset-2"
            >
              Enable at Google
              <ExternalLink size={12} aria-hidden="true" />
            </a>
          </>
        )}
      </p>
      {onDismiss && (
        <button
          type="button"
          onClick={onDismiss}
          aria-label={source ? `Hide the problem with ${source}` : 'Hide this problem'}
          className="-m-1 shrink-0 p-1.5 text-gray-400 hover:text-gray-700 dark:hover:text-gray-200"
        >
          <X size={14} aria-hidden="true" />
        </button>
      )}
    </div>
  );
};
