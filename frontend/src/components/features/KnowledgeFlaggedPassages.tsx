import React from 'react';
import { ShieldAlert } from 'lucide-react';
import { useFlaggedPassages } from '../../lib/knowledgeFlagged';
import { SOURCE_LABELS } from '../../lib/knowledgeSourceLabels';
import { formatServerDate } from '../../lib/serverTime';
import type { KnowledgeFlaggedPassage } from '../../types';
import { Badge } from '../ui/Badge';
import { Button } from '../ui/Button';
import { Card } from '../ui/Card';
import { HelpTip } from '../ui/HelpTip';

const FlaggedPassage: React.FC<{ passage: KnowledgeFlaggedPassage }> = ({ passage }) => (
  <li className="space-y-1">
    <div className="flex flex-wrap items-center gap-2 text-xs text-gray-500 dark:text-gray-400">
      <Badge variant="gray">{SOURCE_LABELS[passage.source.type] ?? passage.source.type}</Badge>
      <span className="font-medium text-gray-700 dark:text-gray-200">{passage.source.title || '(untitled)'}</span>
      {passage.source.date && <span>{formatServerDate(passage.source.date)}</span>}
      {passage.rules.map((rule) => (
        <Badge key={rule} variant="warning">
          {rule.replaceAll('_', ' ')}
        </Badge>
      ))}
    </div>
    {!passage.match && (
      <p className="text-xs text-gray-500 dark:text-gray-400">
        No exact words to mark: the match is in the title, or in disguised or encoded text.
      </p>
    )}
    <p className="text-sm whitespace-pre-line break-words max-h-48 overflow-y-auto" dir="ltr">
      {passage.before}
      {passage.match && (
        <mark className="rounded px-0.5 bg-yellow-200 text-gray-900">{passage.match}</mark>
      )}
      {passage.after}
    </p>
  </li>
);

/**
 * The passages Janus treats as a possible prompt injection, with the words that match, for the user to judge.
 * The text is other people's: it is rendered as plain text, and `data-janus-private` keeps it out of the page
 * outline Janus can read.
 */
export const KnowledgeFlaggedPassages: React.FC = () => {
  const { passages, checked, total, started, loaded, isError, canCheck, check } = useFlaggedPassages();
  const found = passages.length;
  const label = !started ? 'Check passages' : isError ? 'Try again' : 'Check older passages';

  return (
    <Card className="p-4 md:p-6 space-y-4" data-janus-private>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-1">
          <h3 className="text-lg font-bold flex items-center gap-2">
            <ShieldAlert size={18} className="text-primary" />
            Flagged passages
          </h3>
          <HelpTip label="Flagged passages">
            Text that looks like instructions aimed at Janus. When a search returns one, Janus treats the results as data
            only and holds back some actions for that reply. Only you see this list.
          </HelpTip>
        </div>
        {canCheck && (
          <Button variant="secondary" onClick={check}>
            {label}
          </Button>
        )}
      </div>

      {isError && (
        <p className="text-sm text-red-600 dark:text-red-400" role="alert">
          The check failed.
        </p>
      )}
      {started && (loaded || !isError) && (
        <p className="text-sm text-gray-500 dark:text-gray-400" role="status">
          {loaded
            ? `${checked.toLocaleString('en')} of ${total.toLocaleString('en')} passages checked, ${found} flagged.`
            : 'Checking…'}
        </p>
      )}
      {found > 0 && (
        <ol className="space-y-4" aria-label="Flagged passages">
          {passages.map((passage) => (
            <FlaggedPassage key={passage.chunk_id} passage={passage} />
          ))}
        </ol>
      )}
    </Card>
  );
};
