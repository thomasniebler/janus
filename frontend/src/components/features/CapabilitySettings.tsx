import React from 'react';
import { ErrorBoundary } from '../ui/ErrorBoundary';
import { EmbeddingConfig } from './EmbeddingConfig';
import { ImageGenerationConfig } from './ImageGenerationConfig';
import { SpeechConfig } from './SpeechConfig';
import { WebSearchConfig } from './WebSearchConfig';

/**
 * The capabilities on Settings -> AI & Models -> Search, speech & images: semantic search (JAN-241),
 * web search (JAN-211), image generation (JAN-253) and speech. Each one picks a provider from the same
 * list as the default AI backend and reuses the key stored on the Models tab.
 */
export const CapabilitySettings: React.FC<{ isAdmin: boolean }> = ({ isAdmin }) => (
  <>
    <EmbeddingConfig />
    <ErrorBoundary title="Web search configuration crashed">
      <WebSearchConfig isAdmin={isAdmin} />
    </ErrorBoundary>
    <ImageGenerationConfig />
    <SpeechConfig isAdmin={isAdmin} />
  </>
);
