import React, { useState } from 'react';
import axios from 'axios';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { AlertCircle, AudioLines, Check, Cloud } from 'lucide-react';
import { providerLabel } from '../../lib/speech/providers';
import { speechApi, speechQueryKey, type SpeechStatus, type SpeechUpdate } from '../../speechApi';
import { Button } from '../ui/Button';
import { Card, CardContent, CardHeader } from '../ui/Card';
import { Input, Select } from '../ui/Input';

const LANGUAGES: [string, string][] = [
  ['de-DE', 'German'],
  ['en-US', 'English (US)'],
  ['en-GB', 'English (UK)'],
  ['fr-FR', 'French'],
  ['es-ES', 'Spanish'],
  ['it-IT', 'Italian'],
  ['nl-NL', 'Dutch'],
  ['pl-PL', 'Polish'],
  ['pt-PT', 'Portuguese'],
  ['tr-TR', 'Turkish'],
];

const HINT = 'text-xs text-gray-500 dark:text-gray-400';
const WARNING = 'flex items-start gap-2 text-xs text-amber-600 dark:text-amber-400';

const errorMessage = (error: unknown): string => {
  const detail = axios.isAxiosError(error) ? error.response?.data?.detail : null;
  return typeof detail === 'string' ? detail : 'Failed to save the speech settings.';
};

const optionLabel = (provider: string): string => {
  const label = providerLabel(provider);
  return label[0].toUpperCase() + label.slice(1);
};

interface FieldsProps {
  settings: SpeechStatus;
  change: (patch: SpeechUpdate) => void;
}

const RecognitionFields: React.FC<FieldsProps> = ({ settings, change }) => (
  <>
    <Select
      label="Speech recognition"
      value={settings.speech_provider ?? ''}
      onChange={(event) => change({ speech_provider: event.target.value || null, speech_model: null })}
    >
      <option value="">Your browser</option>
      {Object.keys(settings.speech_default_models).map((id) => (
        <option key={id} value={id}>
          {optionLabel(id)}
        </option>
      ))}
    </Select>
    {settings.speech_provider ? (
      <Input
        label="Recognition model"
        value={settings.speech_model ?? ''}
        placeholder={settings.speech_default_models[settings.speech_provider]}
        onChange={(event) => change({ speech_model: event.target.value || null })}
      />
    ) : (
      <p className={HINT}>
        Quality and languages depend on your browser. A provider understands far more: it knows what the chat is about
        and the names Janus knows, and picks the words that fit.
      </p>
    )}
    <Select
      label="Language you speak"
      value={settings.speech_language ?? ''}
      onChange={(event) => change({ speech_language: event.target.value || null })}
    >
      <option value="">{settings.speech_provider ? 'Detect automatically' : "Your browser's language"}</option>
      {LANGUAGES.map(([id, label]) => (
        <option key={id} value={id}>
          {label}
        </option>
      ))}
    </Select>
  </>
);

const VoiceFields: React.FC<FieldsProps> = ({ settings, change }) => (
  <>
    <Select
      label="Voice for spoken replies"
      value={settings.voice_provider ?? ''}
      onChange={(event) => change({ voice_provider: event.target.value || null, voice_model: null, voice_name: null })}
    >
      <option value="">Your device</option>
      {Object.keys(settings.voice_default_models).map((id) => (
        <option key={id} value={id}>
          {optionLabel(id)}
        </option>
      ))}
      <option value="openai" disabled>
        OpenAI (is shutting its voice service down)
      </option>
    </Select>
    {settings.voice_provider && (
      <div className="grid gap-4 sm:grid-cols-2">
        <Input
          label="Voice"
          value={settings.voice_name ?? ''}
          placeholder={settings.voice_default_names[settings.voice_provider]}
          onChange={(event) => change({ voice_name: event.target.value || null })}
        />
        <Input
          label="Voice model"
          value={settings.voice_model ?? ''}
          placeholder={settings.voice_default_models[settings.voice_provider]}
          onChange={(event) => change({ voice_model: event.target.value || null })}
        />
      </div>
    )}
  </>
);

/** What leaves the machine, and what is still missing, for the saved or drafted choice. */
const ProviderNotes: React.FC<{ settings: SpeechStatus; saved: SpeechStatus }> = ({ settings, saved }) => {
  const clouds = [...new Set([settings.speech_provider, settings.voice_provider])].filter((id) => id && id !== 'local');
  const missing = [
    ...new Set([
      !saved.speech_ready && saved.speech_provider === settings.speech_provider ? saved.speech_provider : null,
      !saved.voice_ready && saved.voice_provider === settings.voice_provider ? saved.voice_provider : null,
    ]),
  ].filter((id) => id && id !== 'local');
  return (
    <>
      {clouds.length > 0 && (
        <p className={WARNING} data-testid="speech-cloud-hint">
          <Cloud size={14} className="mt-0.5 shrink-0" />
          Cloud model, billed to the {clouds.map(providerLabel).join(' and ')} key on the Models tab. Recordings go there
          with the last lines of the chat and your topic names; spoken replies go there as text.
        </p>
      )}
      {missing.map((id) => (
        <p key={id} className={WARNING} data-testid="speech-key-missing">
          <AlertCircle size={14} className="mt-0.5 shrink-0" />
          No {providerLabel(id)} API key is stored, so your browser does this until you add one under AI &amp; Models →
          Models.
        </p>
      ))}
    </>
  );
};

/** Settings -> AI & Models -> Search, speech & images: who recognises speech and who reads replies aloud. */
export const SpeechConfig: React.FC<{ isAdmin: boolean }> = ({ isAdmin }) => {
  const queryClient = useQueryClient();
  const { data: saved } = useQuery({ queryKey: speechQueryKey, queryFn: async () => (await speechApi.status()).data });
  const [draft, setDraft] = useState<SpeechUpdate>({});
  const save = useMutation({
    mutationFn: () => speechApi.update(draft),
    onSuccess: (response) => {
      queryClient.setQueryData(speechQueryKey, response.data);
      setDraft({});
    },
  });

  if (!saved) return null;
  const settings: SpeechStatus = { ...saved, ...draft };
  const change = (patch: SpeechUpdate) => {
    setDraft((current) => ({ ...current, ...patch }));
    save.reset();
  };
  const usesServer = settings.speech_provider === 'local' || settings.voice_provider === 'local';

  return (
    <Card data-testid="speech-config">
      <CardHeader>
        <h2 className="text-xl font-bold flex items-center gap-2">
          <AudioLines size={22} className="text-primary" />
          Speech
        </h2>
        <p className="mt-1 text-sm text-gray-500 dark:text-gray-400">
          Who listens when you dictate, talk to Janus or send a voice message on Telegram, and whose voice answers.
        </p>
      </CardHeader>
      <CardContent className="space-y-4">
        <fieldset disabled={!isAdmin} className="space-y-4">
          <RecognitionFields settings={settings} change={change} />
          <VoiceFields settings={settings} change={change} />
          {usesServer && (
            <>
              <Input
                label="Address of your speech server"
                value={settings.speech_base_url ?? ''}
                placeholder="http://localhost:8000/v1"
                onChange={(event) => change({ speech_base_url: event.target.value || null })}
              />
              <p className={HINT}>
                Any server with OpenAI&apos;s audio endpoints works, such as Speaches, LocalAI or a Whisper server. Nothing
                leaves your network.
              </p>
            </>
          )}
        </fieldset>
        <ProviderNotes settings={settings} saved={saved} />
        {isAdmin ? (
          <Button onClick={() => save.mutate()} isLoading={save.isPending}>
            Save speech settings
          </Button>
        ) : (
          <p className={HINT}>Only an administrator can change this.</p>
        )}
        {save.isSuccess && (
          <p role="status" className="flex items-center gap-2 text-sm text-green-600 dark:text-green-400">
            <Check size={16} /> Speech settings saved.
          </p>
        )}
        {save.isError && (
          <p role="alert" className="flex items-center gap-2 text-sm text-red-600 dark:text-red-400">
            <AlertCircle size={16} /> {errorMessage(save.error)}
          </p>
        )}
      </CardContent>
    </Card>
  );
};
