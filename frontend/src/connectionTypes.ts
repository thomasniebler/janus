/** Google and Microsoft connections (Settings -> Connections) and the planner sync result. */
export type ConnectionProvider = 'google' | 'microsoft';

export interface ConnectionStatus {
  provider: ConnectionProvider;
  /** The operator put the OAuth client in settings.toml. */
  configured: boolean;
  connected: boolean;
  account_email?: string | null;
  /** The provider can back a mailbox at all (Outlook mail is not offered). */
  mail_supported: boolean;
  /** The sign-in grants mailbox access. */
  mail_ready: boolean;
  /** The provider can give access to files (Google Drive). */
  files_supported: boolean;
  /** The sign-in grants access to the files. */
  files_ready: boolean;
  /** Janus can change this provider's calendar events at all. */
  calendar_write_supported: boolean;
  /** The sign-in allows it. */
  calendar_write_ready: boolean;
  redirect_uris: string[];
  config_keys: string[];
}

export interface ConnectionsOverview {
  google: ConnectionStatus;
  microsoft: ConnectionStatus;
  /** Whether a coach can read a Polar watch on this server, and what the operator sets for it. */
  polar: { configured: boolean; redirect_uri: string; config_keys: string[] };
}

export interface SyncResult {
  synced_accounts: number;
  errors: string[];
}
