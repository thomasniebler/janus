import { useState } from 'react';
import type { FormEvent } from 'react';
import { Owl } from './Owl';
import type { ConnectionSettings } from './types';

type LoginScreenProps = {
  /** `null` while the saved login is being checked. */
  settings: ConnectionSettings | null;
  error: string | null;
  onLogin: (baseUrl: string, username: string, password: string) => Promise<void>;
};

export function LoginScreen({ settings, error, onLogin }: LoginScreenProps) {
  /** `null` until typed in, so the saved address shows. */
  const [typedUrl, setTypedUrl] = useState<string | null>(null);
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [busy, setBusy] = useState(false);
  const baseUrl = typedUrl ?? settings?.base_url ?? 'http://localhost:8080';
  const unreachable = settings?.unreachable;
  const checking = !settings && !error;

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    await onLogin(baseUrl, username, password);
    setBusy(false);
  }

  const heading = checking ? 'Moment' : unreachable ? 'Offline' : 'Hallo';
  const subline = checking ? 'Ich suche dein Janus' : unreachable ? 'Ich versuche es weiter' : 'Melde dich bei Janus an';
  return (
    <main className="app">
      <header className="top">
        <div><h1>{heading}</h1><p>{subline}</p></div>
        <Owl left={{ kind: unreachable ? 'sleep' : 'follow' }} right={{ kind: unreachable ? 'sleep' : 'follow' }} />
      </header>
      <div className="sheet">
        {!checking && (
          <form className="login" onSubmit={(event) => void submit(event)}>
            <label>Adresse von Janus<input value={baseUrl} onChange={(event) => setTypedUrl(event.target.value)} /></label>
            <label>Benutzername<input autoComplete="username" value={username} onChange={(event) => setUsername(event.target.value)} /></label>
            <label>Passwort<input type="password" autoComplete="current-password" value={password} onChange={(event) => setPassword(event.target.value)} /></label>
            <button className="primary" disabled={busy}>{busy ? 'Moment …' : 'Anmelden'}</button>
            {(error || unreachable) && <p className="login-error" role="alert">{error ?? `Janus ist nicht erreichbar: ${unreachable}`}</p>}
          </form>
        )}
      </div>
    </main>
  );
}
