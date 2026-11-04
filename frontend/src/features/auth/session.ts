import { OidcClient, type StateStore } from 'oidc-client-ts';
import { createRemoteJWKSet, jwtVerify } from 'jose';
import {
  AccountError,
  getCurrentUser,
  type CurrentUser,
} from './currentUserApi';

const transactionKey = 'restropilot.oidc.transaction';
const lifetime = 10 * 60 * 1000;
function clearTransaction() {
  try {
    sessionStorage.removeItem(transactionKey);
  } catch {
    /* Storage may be blocked; in-memory credentials are still cleared. */
  }
}
export const transactionStore: StateStore = {
  async set(key, value) {
    if (value.length > 24000)
      throw new Error('Sign-in transaction is too large.');
    sessionStorage.setItem(
      transactionKey,
      JSON.stringify({ key, value, created: Date.now() }),
    );
  },
  async get(key) {
    try {
      const raw = sessionStorage.getItem(transactionKey);
      if (!raw) return null;
      const entry = JSON.parse(raw);
      if (
        typeof entry.created !== 'number' ||
        entry.created > Date.now() ||
        Date.now() - entry.created > lifetime ||
        typeof entry.value !== 'string' ||
        entry.value.length > 24000
      ) {
        clearTransaction();
        return null;
      }
      return entry.key === key ? entry.value : null;
    } catch {
      clearTransaction();
      return null;
    }
  },
  async remove(key) {
    const value = await this.get(key);
    clearTransaction();
    return value;
  },
  async getAllKeys() {
    try {
      const entry = JSON.parse(
        sessionStorage.getItem(transactionKey) ?? 'null',
      );
      return entry && typeof entry.key === 'string' ? [entry.key] : [];
    } catch {
      return [];
    }
  },
};
export function authSettings() {
  const authority = import.meta.env.VITE_COGNITO_AUTHORITY;
  const domain = import.meta.env.VITE_COGNITO_DOMAIN;
  const clientId = import.meta.env.VITE_COGNITO_CLIENT_ID;
  if (!authority || !domain || !clientId) return null;
  try {
    const issuer = new URL(authority);
    const hosted = new URL(domain);
    if (
      issuer.protocol !== 'https:' ||
      hosted.protocol !== 'https:' ||
      issuer.username ||
      issuer.password ||
      issuer.search ||
      issuer.hash ||
      hosted.username ||
      hosted.password ||
      hosted.search ||
      hosted.hash ||
      hosted.pathname !== '/' ||
      !/^[a-zA-Z0-9]+$/.test(clientId)
    )
      return null;
    if (window.location.origin !== 'http://127.0.0.1:5173') return null;
    return {
      authority: issuer.href.replace(/\/$/, ''),
      domain: hosted.origin,
      clientId,
    };
  } catch {
    return null;
  }
}
export function createAuthClient() {
  const config = authSettings();
  if (!config)
    throw new Error('Sign-in configuration is not available for this origin.');
  return new OidcClient({
    authority: config.authority,
    client_id: config.clientId,
    redirect_uri: 'http://127.0.0.1:5173/auth/callback',
    response_type: 'code',
    scope: 'openid',
    loadUserInfo: false,
    disablePKCE: false,
    stateStore: transactionStore,
    staleStateAgeInSeconds: 600,
    requestTimeoutInSeconds: 15,
    fetchRequestCredentials: 'omit',
    metadata: {
      issuer: config.authority,
      authorization_endpoint: `${config.domain}/oauth2/authorize`,
      token_endpoint: `${config.domain}/oauth2/token`,
      jwks_uri: `${config.authority}/.well-known/jwks.json`,
    },
  });
}
type Session = { account: CurrentUser | null; revision: number };
let snapshot: Session = { account: null, revision: 0 };
let accessToken: string | null = null;
let expiresAt = 0;
let expiryTimer: ReturnType<typeof setTimeout> | undefined;
let pending: AbortController | null = null;
let callback: Promise<CurrentUser> | null = null;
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
  clearTimeout(expiryTimer);
  pending?.abort();
  pending = null;
  accessToken = null;
  expiresAt = 0;
  clearTransaction();
  publish(null);
}
export function accountAccessToken() {
  if (!accessToken || Date.now() >= expiresAt)
    throw new Error('Please sign in to access this report.');
  return accessToken;
}
export async function startSignIn() {
  clearSession();
  callback = null;
  const revision = snapshot.revision;
  const request = await createAuthClient().createSigninRequest({
    nonce: crypto.randomUUID(),
  });
  if (snapshot.revision !== revision) throw new Error('Sign-in cancelled.');
  window.location.assign(request.url);
}
export function completeSignIn(url = window.location.href) {
  if (callback) return callback;
  const revision = snapshot.revision;
  const controller = new AbortController();
  pending = controller;
  callback = (async () => {
    try {
      const response = await createAuthClient().processSigninResponse(url);
      if (
        !response.access_token ||
        !response.expires_at ||
        response.expires_at * 1000 <= Date.now()
      )
        throw new Error('Your sign-in has expired. Please try again.');
      const config = authSettings();
      if (!config || !response.id_token)
        throw new Error('Identity token missing.');
      const keys = createRemoteJWKSet(
        new URL(`${config.authority}/.well-known/jwks.json`),
        { timeoutDuration: 15000 },
      );
      const identity = await jwtVerify(response.id_token, keys, {
        issuer: config.authority,
        audience: config.clientId,
        algorithms: ['RS256'],
        requiredClaims: ['exp', 'iat', 'sub', 'nonce'],
      });
      if (identity.payload.token_use !== 'id')
        throw new Error('Wrong token type.');
      const account = await getCurrentUser(
        response.access_token,
        controller.signal,
      );
      if (controller.signal.aborted || revision !== snapshot.revision)
        throw new Error('Sign-in cancelled.');
      accessToken = response.access_token;
      expiresAt = response.expires_at * 1000;
      publish(account);
      expiryTimer = setTimeout(
        () => {
          clearSession();
          window.location.replace('/login');
        },
        Math.min(expiresAt - Date.now(), 2147483647),
      );
      return account;
    } catch (error) {
      if (snapshot.revision === revision) clearSession();
      if (error instanceof AccountError) throw error;
      // eslint-disable-next-line preserve-caught-error -- Provider errors may include sensitive callback details.
      throw new Error(
        'Sign-in could not be completed. The request may have expired, been cancelled, or your account may not have restaurant access. Please start again.',
      );
    } finally {
      callback = null;
    }
  })();
  return callback;
}
export function signOut() {
  const settings = authSettings();
  clearSession();
  // A full navigation drops in-memory chats, scoped caches and pending page requests.
  const destination = settings
    ? `${settings.domain}/logout?${new URLSearchParams({ client_id: settings.clientId, logout_uri: 'http://127.0.0.1:5173/login' })}`
    : '/login';
  window.location.replace(destination);
}
