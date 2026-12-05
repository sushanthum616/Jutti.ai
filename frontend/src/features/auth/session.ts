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
import { onboardingEnabled } from './restaurantVerificationApi';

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

type Session = {
  account: CurrentUser | null;
  revision: number;
  applicant?: boolean;
};
type CallbackOperation = {
  generation: number;
  url: string;
  controller: AbortController;
  promise: Promise<CurrentUser | null>;
};
let snapshot: Session = { account: null, revision: 0 };
let accessToken: string | null = null;
let applicantCredential: AccountSession | null = null;
let refresh: { controller: AbortController; promise: Promise<boolean> } | null =
  null;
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
function publish(account: CurrentUser | null, applicant = false) {
  snapshot = {
    account,
    revision: snapshot.revision + 1,
    ...(applicant ? { applicant: true } : {}),
  };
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
  applicantCredential = null;
  refresh?.controller.abort();
  refresh = null;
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
  if (!snapshot.account || !accessToken || Date.now() >= expiresAt)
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
      if (owner !== generation || (!accessToken && !applicantCredential))
        return;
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

async function startAuthentication(signup = false) {
  clearSession();
  const owner = generation;
  try {
    let url = await getProtocol().beginSignin();
    if (signup) {
      const destination = new URL(url);
      if (
        destination.origin !== authSettings()?.domain ||
        destination.pathname !== '/oauth2/authorize'
      )
        throw new Error('Invalid sign-up destination.');
      destination.pathname = '/signup';
      url = destination.toString();
    }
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
): Promise<CurrentUser | null> {
  let verified = false;
  try {
    requireOwner(operation);
    const credential = await getProtocol().completeSignin(operation.url);
    requireOwner(operation);
    verified = true;
    if (!hasTimeRemaining(credential)) throw new Error('Sign-in expired.');
    let account: CurrentUser | null;
    try {
      account = await getCurrentUser(
        credential.accessToken,
        operation.controller.signal,
      );
    } catch (error) {
      if (
        !onboardingEnabled() ||
        !(error instanceof AccountError) ||
        error.kind !== 'denied'
      )
        throw error;
      account = null;
    }
    requireOwner(operation);
    if (!hasTimeRemaining(credential)) throw new Error('Sign-in expired.');
    accessToken = account ? credential.accessToken : null;
    applicantCredential = account ? null : credential;
    expiresAt = credential.expiresAt;
    publish(account, account === null);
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
): Promise<CurrentUser | null> {
  // StrictMode may repeat the same callback; unrelated callbacks must not borrow it.
  if (callback) {
    return callback.generation === generation && callback.url === url
      ? callback.promise
      : Promise.reject(new Error(failureMessage));
  }
  if (requiresFreshStart || snapshot.account || snapshot.applicant)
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
export function cancelSignInCallback(completion: Promise<CurrentUser | null>) {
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

/** Applicant credentials are never accepted by operational resource helpers. */
export function applicantAccessToken() {
  if (
    !snapshot.applicant ||
    !applicantCredential ||
    !hasTimeRemaining(applicantCredential)
  )
    throw new AccountError(
      'signed-out',
      'Please sign in to apply for restaurant access.',
    );
  return applicantCredential.accessToken;
}

/** Only a fresh /me response can promote an applicant into an operational session. */
export function refreshRestaurantAccess(): Promise<boolean> {
  if (refresh) return refresh.promise;
  const owner = generation;
  const controller = new AbortController();
  const token = applicantAccessToken();
  const current = { controller, promise: Promise.resolve(false) };
  current.promise = (async () => {
    try {
      const account = await getCurrentUser(token, controller.signal);
      if (
        owner !== generation ||
        controller.signal.aborted ||
        !applicantCredential ||
        !hasTimeRemaining(applicantCredential)
      )
        throw new AccountError('cancelled', 'Account lookup cancelled.');
      accessToken = token;
      applicantCredential = null;
      publish(account);
      return true;
    } catch (error) {
      if (owner !== generation || controller.signal.aborted)
        throw new AccountError('cancelled', 'Account lookup cancelled.');
      if (error instanceof AccountError && error.kind === 'denied')
        return false;
      if (error instanceof AccountError && error.kind === 'signed-out')
        clearSession();
      throw error;
    } finally {
      if (refresh === current) refresh = null;
    }
  })();
  refresh = current;
  return current.promise;
}

export function startSignIn() {
  return startAuthentication();
}
export function startSignUp() {
  if (
    !onboardingEnabled() ||
    import.meta.env.VITE_COGNITO_SELF_REGISTRATION_ENABLED !== 'true'
  )
    return Promise.reject(
      new Error('New logins are currently invitation-only.'),
    );
  return startAuthentication(true);
}
