import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import App from './App.tsx'
import { clearBadgeWhenOpened } from './lib/appBadge'
import { installStaleChunkReload } from './lib/staleChunkReload'
import { tolerateTranslatedPage } from './lib/translatedPage'

// Reload into a new build when a deploy removed a lazy chunk's dependencies (JAN-179).
installStaleChunkReload()
// Keep the app alive when the browser translates the page.
tolerateTranslatedPage()
clearBadgeWhenOpened()

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
