import {
  CognitoProtocol,
  clearPendingCognitoSignin,
  validateCognitoProtocolConfig,
  type CognitoProtocolConfig,
} from './cognitoProtocol';
import {
  AccountError,
  getCurrentUser,
  type AccountSession,
  type CurrentUser,
} from './currentUserApi';

const callbackUri = 'http://127.0.0.1:5173/auth/callback';
const failureMessage =
  'Sign-in could not be completed. The request may have expired, been cancelled, or your account may not have restaurant access. Please start again.';

function clearLegacyTransaction() {
  try {
    // Discard only the old protocol's exact key; never migrate or trust it.
    sessionStorage.removeItem('restropilot.oidc.transaction');
  } catch {
    // Blocked storage must not prevent in-memory sign-out.
  }
}

export function authSettings() {
  const authority = import.meta.env.VITE_COGNITO_AUTHORITY;
  const domain = import.meta.env.VITE_COGNITO_DOMAIN;
  const clientId = import.meta.env.VITE_COGNITO_CLIENT_ID;
  if (!authority || !domain || !clientId) return null;
  try {
    if (window.location.origin !== 'http://127.0.0.1:5173') return null;
    validateCognitoProtocolConfig({
      issuer: authority,
      domain,
      clientId,
      redirectUri: callbackUri,
    });
    return { authority, domain, clientId };
  } catch {
    return null;
  }
}

let protocol: CognitoProtocol | undefined;
let protocolConfiguration: string | undefined;
function getProtocol() {
  const settings = authSettings();
  if (!settings)
    throw new Error('Sign-in configuration is not available for this origin.');
  const config: CognitoProtocolConfig = {
    issuer: settings.authority,
    domain: settings.domain,
    clientId: settings.clientId,
    redirectUri: callbackUri,
  };
  const fingerprint = JSON.stringify(config);
  if (protocol && protocolConfiguration !== fingerprint)
    throw new Error('Sign-in configuration changed. Reload before signing in.');
  if (!protocol) {
    clearLegacyTransaction();
    // A fresh callback page must consume existing state without clearing it.
    protocol = new CognitoProtocol(config, sessionStorage);
    protocolConfiguration = fingerprint;
  }
  return protocol;
}

type Session = { account: CurrentUser | null; revision: number };
type CallbackOperation = {
  generation: number;
  url: string;
  controller: AbortController;
  promise: Promise<CurrentUser>;
};
let snapshot: Session = { account: null, revision: 0 };
let accessToken: string | null = null;
let expiresAt = 0;
let expiryTimer: ReturnType<typeof setTimeout> | undefined;
let generation = 0;
// A fresh redirect page may complete saved state; explicit clearing revokes it locally.
let requiresFreshStart = false;
let callback: CallbackOperation | null = null;
const listeners = new Set<() => void>();
export const getSession = () => snapshot;
export const subscribeSession = (listener: () => void) => {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
};
function publish(account: CurrentUser | null) {
  snapshot = { account, revision: snapshot.revision + 1 };
  listeners.forEach((listener) => listener());
}
export function clearSession() {
  ++generation;
  requiresFreshStart = true;
  clearTimeout(expiryTimer);
  expiryTimer = undefined;
  const previous = callback;
  callback = null;
  previous?.controller.abort();
  accessToken = null;
  expiresAt = 0;
  try {
    if (protocol) protocol.cancel();
    else clearPendingCognitoSignin(sessionStorage);
  } catch {
    // cancel invalidates protocol results before a storage failure can throw.
    // Credentials, pending account reads and subscribers must still be cleared.
  }
  clearLegacyTransaction();
  publish(null);
}
export function accountAccessToken() {
  if (!accessToken || Date.now() >= expiresAt)
    throw new Error('Please sign in to access this report.');
  return accessToken;
}
function owns(operation: CallbackOperation) {
  return (
    callback === operation &&
    operation.generation === generation &&
    !operation.controller.signal.aborted
  );
}
function requireOwner(operation: CallbackOperation) {
  if (!owns(operation)) throw new Error('Sign-in cancelled.');
}
function hasTimeRemaining(credential: AccountSession) {
  return (
    Number.isSafeInteger(credential.expiresAt) &&
    credential.expiresAt > Date.now()
  );
}
function scheduleExpiry(owner: number) {
  expiryTimer = setTimeout(
    () => {
      if (owner !== generation || !accessToken) return;
      if (Date.now() < expiresAt) {
        scheduleExpiry(owner);
        return;
      }
      clearSession();
      window.location.replace('/login');
    },
    Math.min(Math.max(0, expiresAt - Date.now()), 2147483647),
  );
}

export async function startSignIn() {
  clearSession();
  const owner = generation;
  try {
    const url = await getProtocol().beginSignin();
    if (generation !== owner) throw new Error('Sign-in cancelled.');
    requiresFreshStart = false;
    window.location.assign(url);
  } catch {
    if (generation !== owner) throw new Error('Sign-in cancelled.');
    clearSession();
    throw new Error(
      'Sign-in could not be started. Please check the configuration and try again.',
    );
  }
}

async function finishSignIn(
  operation: CallbackOperation,
): Promise<CurrentUser> {
  let verified = false;
  try {
    requireOwner(operation);
    const credential = await getProtocol().completeSignin(operation.url);
    requireOwner(operation);
    verified = true;
    if (!hasTimeRemaining(credential)) throw new Error('Sign-in expired.');
    const account = await getCurrentUser(
      credential.accessToken,
      operation.controller.signal,
    );
    requireOwner(operation);
    if (!hasTimeRemaining(credential)) throw new Error('Sign-in expired.');
    accessToken = credential.accessToken;
    expiresAt = credential.expiresAt;
    publish(account);
    requireOwner(operation);
    scheduleExpiry(operation.generation);
    return account;
  } catch (error) {
    const current = owns(operation);
    // Protocol rejection may mean an old state arrived while a new one is pending.
    // Only an accepted, current credential owns cleanup of failed account lookup.
    if (verified && current) clearSession();
    if (current && error instanceof AccountError) throw error;
    // eslint-disable-next-line preserve-caught-error -- Provider errors may contain sensitive callback values.
    throw new Error(failureMessage);
  } finally {
    // Old operations must never detach a newer callback or its controller.
    if (callback === operation) callback = null;
  }
}

export function completeSignIn(
  url = window.location.href,
): Promise<CurrentUser> {
  // StrictMode may repeat the same callback; unrelated callbacks must not borrow it.
  if (callback) {
    return callback.generation === generation && callback.url === url
      ? callback.promise
      : Promise.reject(new Error(failureMessage));
  }
  if (requiresFreshStart || snapshot.account)
    return Promise.reject(new Error(failureMessage));
  const operation: CallbackOperation = {
    generation,
    url,
    controller: new AbortController(),
    promise: Promise.resolve().then(() => finishSignIn(operation)),
  };
  callback = operation;
  return operation.promise;
}
/** Unmount cleanup may cancel only the operation the callback page started. */
export function cancelSignInCallback(completion: Promise<CurrentUser>) {
  if (callback && callback.promise === completion && owns(callback))
    clearSession();
}

export function signOut() {
  const settings = authSettings();
  clearSession();
  // Full navigation drops in-memory chats, scoped caches and pending page requests.
  const destination = settings
    ? settings.domain +
      '/logout?' +
      new URLSearchParams({
        client_id: settings.clientId,
        logout_uri: 'http://127.0.0.1:5173/login',
      })
    : '/login';
  window.location.replace(destination);
}
