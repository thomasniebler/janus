import React, { useCallback, useEffect, useRef, useState } from 'react';
import { RefreshCcw } from 'lucide-react';
import { buildWebSocketUrl } from '../../lib/network';
import { Button } from '../ui/Button';
import { Card } from '../ui/Card';
import { JanusMarkdown } from './JanusMarkdown';

type BriefingSocket = WebSocket & { janusIntentionalClose?: boolean };

/** Lines of a long briefing shown before "Show all". */
const FOLDED_CLASS = 'max-h-40 overflow-hidden';
const LONG_BRIEFING_CHARS = 600;

/**
 * Today's briefing as a card on the Day page. Opening the page only shows what today's run
 * already wrote; the button asks Janus to write it (again) now.
 */
export const BriefingWidget: React.FC = () => {
  const [isOpen, setIsOpen] = useState(false);
  const [briefing, setBriefing] = useState('');
  const [isBriefingLoading, setIsBriefingLoading] = useState(false);
  const [connectionError, setConnectionError] = useState<string | null>(null);
  const briefingSocketRef = useRef<WebSocket | null>(null);
  const streamCompletedRef = useRef(false);

  // Opening shows today's briefing (the Morning briefing automation's latest run) and never
  // starts a run; refreshing asks Janus to run that automation again now.
  const startBriefing = useCallback((refresh: boolean = false) => {
    const previousSocket = briefingSocketRef.current as BriefingSocket | null;
    if (previousSocket) {
      previousSocket.janusIntentionalClose = true;
      previousSocket.close();
    }

    setIsBriefingLoading(true);
    setBriefing('');
    setConnectionError(null);
    streamCompletedRef.current = false;

    let timezone: string;
    try {
      timezone = Intl.DateTimeFormat().resolvedOptions().timeZone || '';
    } catch {
      timezone = '';
    }
    const params = new URLSearchParams();
    params.set(refresh ? 'refresh' : 'existing', '1');
    if (timezone) params.set('timezone', timezone);
    const query = params.toString();
    const wsUrl = `${buildWebSocketUrl('/ws/briefing')}${query ? `?${query}` : ''}`;
    const socket = new WebSocket(wsUrl) as BriefingSocket;

    socket.onmessage = (event) => {
      if (event.data === '__START__') {
        setBriefing('');
      } else if (event.data === '__END__') {
        streamCompletedRef.current = true;
        setIsBriefingLoading(false);
      } else if (event.data.startsWith('__ERROR__:')) {
        const errorMsg = event.data.slice('__ERROR__:'.length);
        setIsBriefingLoading(false);
        setConnectionError(errorMsg || 'The briefing could not be written.');
      } else {
        setBriefing((prev) => prev + event.data);
      }
    };

    socket.onclose = () => {
      if (briefingSocketRef.current !== socket) return;
      briefingSocketRef.current = null;
      setIsBriefingLoading(false);
      if (!streamCompletedRef.current && !socket.janusIntentionalClose) {
        setConnectionError((current) => current ?? 'The briefing was interrupted.');
      }
    };

    socket.onerror = () => {
      if (briefingSocketRef.current !== socket) return;
      setIsBriefingLoading(false);
      setConnectionError('The briefing could not be loaded.');
    };

    briefingSocketRef.current = socket;
  }, []);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      startBriefing();
    }, 0);

    return () => {
      window.clearTimeout(timer);
      const socket = briefingSocketRef.current as BriefingSocket | null;
      if (socket) {
        socket.janusIntentionalClose = true;
        socket.close();
      }
    };
  }, [startBriefing]);

  const isLong = briefing.length > LONG_BRIEFING_CHARS;

  return (
    <Card className="px-5 py-4" role="region" aria-label="Briefing" data-ui-section="briefing">
      <div className="flex items-center justify-between gap-3">
        <h2 className="text-base font-bold">Briefing</h2>
        <Button
          variant="ghost"
          size="sm"
          onClick={() => startBriefing(true)}
          disabled={isBriefingLoading}
          aria-label="Refresh briefing"
          title="Refresh briefing"
          icon={<RefreshCcw size={18} className={isBriefingLoading ? 'animate-spin' : ''} />}
        />
      </div>
      {connectionError && (
        <p role="alert" className="mt-1 flex flex-wrap items-center gap-3 text-sm text-red-600 dark:text-red-400">
          <span>{connectionError}</span>
          <button type="button" className="font-semibold underline underline-offset-2" onClick={() => startBriefing(true)}>
            Retry
          </button>
        </p>
      )}
      {briefing && (
        <>
          <div
            className={`prose prose-sm mt-1 max-w-none dark:prose-invert prose-headings:font-semibold prose-p:my-2 prose-ul:my-2 prose-li:my-1 ${
              isLong && !isOpen ? FOLDED_CLASS : ''
            }`}
          >
            <JanusMarkdown>{briefing}</JanusMarkdown>
          </div>
          {isLong && (
            <button
              type="button"
              className="mt-2 text-sm font-semibold underline underline-offset-2"
              aria-expanded={isOpen}
              onClick={() => setIsOpen((open) => !open)}
            >
              {isOpen ? 'Show less' : 'Show all'}
            </button>
          )}
        </>
      )}
      {!briefing && isBriefingLoading && <p className="mt-1 text-sm text-gray-500 dark:text-gray-400">One moment …</p>}
      {!briefing && !isBriefingLoading && !connectionError && (
        <p className="mt-1 flex flex-wrap items-center gap-3 text-sm text-gray-500 dark:text-gray-400">
          <span>No briefing yet today.</span>
          <button
            type="button"
            className="font-semibold text-gray-900 underline underline-offset-2 dark:text-gray-100"
            onClick={() => startBriefing(true)}
          >
            Write it now
          </button>
        </p>
      )}
    </Card>
  );
};
