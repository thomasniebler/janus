import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { ShieldCheck } from 'lucide-react';

import { loginCodeApi, loginCodeKey, type LoginCodeEnrolment } from '../../lib/loginCodeApi';
import { requestErrorMessage } from '../../lib/requestErrors';
import { Button } from '../ui/Button';
import { Card, CardContent, CardHeader } from '../ui/Card';
import { Input } from '../ui/Input';

const Problem: React.FC<{ error: unknown; fallback: string }> = ({ error, fallback }) =>
  error ? (
    <p role="alert" className="text-sm text-red-600 dark:text-red-400">
      {requestErrorMessage(error, fallback)}
    </p>
  ) : null;

/** Step 1: the password again, then a secret for the authenticator app. */
const StartForm: React.FC<{ onStarted: (enrolment: LoginCodeEnrolment) => void }> = ({ onStarted }) => {
  const [password, setPassword] = useState('');
  const start = useMutation({ mutationFn: () => loginCodeApi.start(password), onSuccess: onStarted });
  return (
    <form
      className="space-y-4"
      onSubmit={(event) => {
        event.preventDefault();
        start.mutate();
      }}
    >
      <p className="text-sm">
        Sign-in asks only for your password. With a login code it also asks for six digits from an authenticator app on
        your phone, so a stolen password is not enough.
      </p>
      <Input
        label="Your password"
        type="password"
        autoComplete="current-password"
        required
        value={password}
        onChange={(event) => setPassword(event.target.value)}
      />
      <Problem error={start.error} fallback="The setup could not be started." />
      <Button type="submit" disabled={!password || start.isPending}>
        Set up a login code
      </Button>
    </form>
  );
};

/** Step 2: add Janus to the app and prove it with a first code. */
const ConfirmForm: React.FC<{ enrolment: LoginCodeEnrolment; onConfirmed: (recovery: string[]) => void }> = ({
  enrolment,
  onConfirmed,
}) => {
  const [code, setCode] = useState('');
  const confirm = useMutation({ mutationFn: () => loginCodeApi.confirm(code), onSuccess: onConfirmed });
  return (
    <form
      className="space-y-4"
      onSubmit={(event) => {
        event.preventDefault();
        confirm.mutate();
      }}
    >
      <p className="text-sm">
        Add Janus to your authenticator app: scan the picture, open the link on your phone, or type the key. Nothing
        changes at sign-in until you enter a first code here.
      </p>
      {enrolment.qr && <img src={enrolment.qr} alt="QR code for your authenticator app" className="h-44 w-44 rounded bg-white p-1" />}
      <p className="text-sm">
        <a href={enrolment.uri} className="underline">
          Open in my authenticator app
        </a>
      </p>
      <p className="text-sm">
        Key: <code className="break-all font-mono">{enrolment.secret}</code>
      </p>
      <Input
        label="Code from the app"
        inputMode="numeric"
        autoComplete="one-time-code"
        required
        value={code}
        onChange={(event) => setCode(event.target.value)}
      />
      <Problem error={confirm.error} fallback="That code was not accepted." />
      <Button type="submit" disabled={code.trim().length < 6 || confirm.isPending}>
        Switch the login code on
      </Button>
    </form>
  );
};

/** Step 3: the recovery codes, shown this once. */
const RecoveryCodes: React.FC<{ codes: string[]; onSaved: () => void }> = ({ codes, onSaved }) => (
  <div className="space-y-4">
    <p className="text-sm font-semibold">The login code is on. Save these recovery codes now; they are not shown again.</p>
    <p className="text-sm">
      Each one signs you in once when your phone is not at hand. Without phone and recovery codes, only someone with
      access to the server can switch the code off.
    </p>
    <ul aria-label="Recovery codes" className="grid grid-cols-2 gap-2 font-mono text-sm">
      {codes.map((code) => (
        <li key={code} className="rounded border border-gray-200 px-2 py-1 dark:border-gray-700">
          {code}
        </li>
      ))}
    </ul>
    <Button type="button" onClick={onSaved}>
      I saved them
    </Button>
  </div>
);

/** The code is on: how many recovery codes are left, and the way back to the password alone. */
const OffForm: React.FC<{ recoveryLeft: number; onOff: () => void }> = ({ recoveryLeft, onOff }) => {
  const [password, setPassword] = useState('');
  const [code, setCode] = useState('');
  const off = useMutation({ mutationFn: () => loginCodeApi.off(password, code), onSuccess: onOff });
  return (
    <form
      className="space-y-4"
      onSubmit={(event) => {
        event.preventDefault();
        off.mutate();
      }}
    >
      <p className="text-sm">
        Sign-in with your password asks for a code from your authenticator app. You have {recoveryLeft} recovery{' '}
        {recoveryLeft === 1 ? 'code' : 'codes'} left.
      </p>
      <div className="grid gap-4 md:grid-cols-2">
        <Input
          label="Your password"
          type="password"
          autoComplete="current-password"
          required
          value={password}
          onChange={(event) => setPassword(event.target.value)}
        />
        <Input
          label="Code from the app, or a recovery code"
          autoComplete="one-time-code"
          required
          value={code}
          onChange={(event) => setCode(event.target.value)}
        />
      </div>
      <Problem error={off.error} fallback="The login code could not be switched off." />
      <Button type="submit" variant="secondary" disabled={!password || code.trim().length < 6 || off.isPending}>
        Switch the login code off
      </Button>
    </form>
  );
};

/** Settings card for the second step at sign-in: a one-time code from an authenticator app. */
export const LoginCodeCard: React.FC = () => {
  const queryClient = useQueryClient();
  const { data, error } = useQuery({ queryKey: loginCodeKey, queryFn: loginCodeApi.status });
  const [enrolment, setEnrolment] = useState<LoginCodeEnrolment | null>(null);
  const [recovery, setRecovery] = useState<string[] | null>(null);
  const refresh = () => queryClient.invalidateQueries({ queryKey: loginCodeKey });

  let body: React.ReactNode = null;
  if (recovery) {
    body = <RecoveryCodes codes={recovery} onSaved={() => setRecovery(null)} />;
  } else if (data?.enabled) {
    body = <OffForm recoveryLeft={data.recovery_codes_left} onOff={refresh} />;
  } else if (enrolment) {
    body = (
      <ConfirmForm
        enrolment={enrolment}
        onConfirmed={(codes) => {
          setEnrolment(null);
          setRecovery(codes);
          void refresh();
        }}
      />
    );
  } else if (data) {
    body = <StartForm onStarted={setEnrolment} />;
  }

  return (
    <Card>
      <CardHeader>
        <div className="space-y-2">
          <h2 className="flex items-center gap-2 text-xl font-bold">
            <ShieldCheck size={22} className="text-primary" />
            Login code
          </h2>
          <p className="text-sm text-gray-500 dark:text-gray-400">
            A second step after your password. Signing in with Google and devices with their own token are not asked.
          </p>
        </div>
      </CardHeader>
      <CardContent className="space-y-5">
        <Problem error={!data ? error : null} fallback="The state of your login code could not be loaded." />
        {body}
      </CardContent>
    </Card>
  );
};
