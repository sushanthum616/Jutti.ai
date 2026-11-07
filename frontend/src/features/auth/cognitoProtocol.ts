import { OidcClient, SigninState, type StateStore } from 'oidc-client-ts';
import type { AccountSession } from './currentUserApi';
import { createIdTokenValidator } from './idTokenValidation';
import { CognitoProtocolError, RedirectStateStore } from './redirectStateStore';

export type CognitoProtocolConfig = Readonly<{
  issuer: string;
  clientId: string;
  domain: string;
  redirectUri: string;
}>;

/** Clear saved redirect state even when a page has not created its protocol owner. */
export function clearPendingCognitoSignin(storage: Storage): void {
  new RedirectStateStore(storage).clear();
}

/** This slice accepts only the approved local callback. Deployment is a later gate. */
export function validateCognitoProtocolConfig(config: CognitoProtocolConfig) {
  const issuer = new URL(config.issuer);
  const domain = new URL(config.domain);
  const match =
    /^https:\/\/cognito-idp\.([a-z]{2}-[a-z]+-\d)\.amazonaws\.com\/([A-Za-z0-9_-]+)$/.exec(
      config.issuer,
    );
  if (
    !match ||
    !match[2].startsWith(match[1] + '_') ||
    !/^[A-Za-z0-9]{1,128}$/.test(config.clientId) ||
    domain.protocol !== 'https:' ||
    domain.username ||
    domain.password ||
    domain.port ||
    domain.pathname !== '/' ||
    domain.search ||
    domain.hash ||
    domain.origin !== config.domain ||
    !new RegExp(
      '^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\\.auth\\.' +
        match[1].replaceAll('-', '\\-') +
        '\\.amazoncognito\\.com$',
    ).test(domain.hostname) ||
    issuer.origin + issuer.pathname !== config.issuer ||
    config.redirectUri !== 'http://127.0.0.1:5173/auth/callback'
  )
    throw new CognitoProtocolError('invalid-response');
}

/**
 * Offline-tested protocol primitive. No navigation, React/session publication,
 * refresh flow, user storage, real provider configuration or runtime enablement.
 */
export class CognitoProtocol {
  private readonly config: CognitoProtocolConfig;
  private readonly store: RedirectStateStore;
  private readonly validateIdToken: ReturnType<typeof createIdTokenValidator>;
  private generation = 0;
  private activeCallback: number | null = null;

  constructor(
    config: CognitoProtocolConfig,
    storage: Storage,
    private readonly now: () => number = Date.now,
  ) {
    try {
      validateCognitoProtocolConfig(config);
    } catch {
      throw new CognitoProtocolError('invalid-response');
    }
    this.config = Object.freeze({ ...config });
    this.store = new RedirectStateStore(storage, now);
    this.validateIdToken = createIdTokenValidator(
      config.issuer,
      config.clientId,
      now,
    );
  }

  private check(generation: number) {
    if (generation !== this.generation)
      throw new CognitoProtocolError('cancelled');
  }

  private client(store: StateStore) {
    return new OidcClient({
      authority: this.config.issuer,
      client_id: this.config.clientId,
      redirect_uri: this.config.redirectUri,
      response_type: 'code',
      response_mode: 'query',
      scope: 'openid',
      disablePKCE: false,
      loadUserInfo: false,
      requestTimeoutInSeconds: 15,
      fetchRequestCredentials: 'omit',
      stateStore: store,
      metadata: {
        issuer: this.config.issuer,
        authorization_endpoint: this.config.domain + '/oauth2/authorize',
        token_endpoint: this.config.domain + '/oauth2/token',
        jwks_uri: this.config.issuer + '/.well-known/jwks.json',
      },
    });
  }

  async beginSignin(): Promise<string> {
    const generation = ++this.generation;
    this.store.clear();
    const guarded: StateStore = {
      set: async (key, value) => {
        this.check(generation);
        await this.store.set(key, value);
      },
      get: async (key) => {
        this.check(generation);
        return this.store.get(key);
      },
      remove: async (key) => {
        this.check(generation);
        return this.store.remove(key);
      },
      getAllKeys: async () => {
        this.check(generation);
        return this.store.getAllKeys();
      },
    };
    try {
      const request = await this.client(guarded).createSigninRequest({
        nonce: crypto.randomUUID(),
      });
      this.check(generation);
      return request.url;
    } catch (error) {
      if (generation !== this.generation)
        throw new CognitoProtocolError('cancelled');
      if (error instanceof CognitoProtocolError) throw error;
      throw new CognitoProtocolError('unavailable');
    }
  }

  cancel(): void {
    ++this.generation;
    this.store.clear();
  }

  async completeSignin(callbackUrl: string): Promise<AccountSession> {
    const generation = this.generation;
    if (this.activeCallback === generation)
      throw new CognitoProtocolError('invalid-response');
    this.activeCallback = generation;
    try {
      const url = new URL(callbackUrl);
      const params = url.searchParams;
      if (
        callbackUrl.length > 8192 ||
        url.origin + url.pathname !== this.config.redirectUri ||
        url.username ||
        url.password ||
        url.hash ||
        ['state', 'code', 'error', 'iss'].some(
          (key) => params.getAll(key).length > 1,
        ) ||
        !/^[A-Za-z0-9_-]{1,128}$/.test(params.get('state') ?? '') ||
        !!params.get('code') === !!params.get('error') ||
        (params.has('iss') && params.get('iss') !== this.config.issuer) ||
        (params.get('code')?.length ?? 0) > 4096
      )
        throw new CognitoProtocolError('invalid-response');

      const id = params.get('state')!;
      // Consume before any code exchange. Parallel/reloaded callbacks cannot replay it.
      const raw = await this.store.remove(id);
      this.check(generation);
      if (!raw) throw new CognitoProtocolError('invalid-response');
      const state = await SigninState.fromStorageString(raw);
      this.check(generation);
      if (
        state.id !== id ||
        state.authority !== this.config.issuer ||
        state.client_id !== this.config.clientId ||
        state.redirect_uri !== this.config.redirectUri ||
        state.scope !== 'openid' ||
        state.response_mode !== 'query' ||
        typeof state.code_verifier !== 'string' ||
        !/^[A-Za-z0-9._~-]{43,128}$/.test(state.code_verifier) ||
        state.client_secret ||
        (state.extraTokenParams &&
          Object.keys(state.extraTokenParams).length > 0) ||
        typeof state.nonce !== 'string' ||
        !/^[A-Za-z0-9_-]{16,128}$/.test(state.nonce)
      )
        throw new CognitoProtocolError('invalid-response');

      // The library consumes this private handoff once; nothing stores returned tokens.
      let pending: string | null = raw;
      const handoff: StateStore = {
        set: async () => {
          throw new CognitoProtocolError('invalid-response');
        },
        get: async (key) => {
          this.check(generation);
          return key === id ? pending : null;
        },
        remove: async (key) => {
          this.check(generation);
          if (key !== id) return null;
          const result = pending;
          pending = null;
          return result;
        },
        getAllKeys: async () => (pending ? [id] : []),
      };
      const result =
        await this.client(handoff).processSigninResponse(callbackUrl);
      this.check(generation);
      const expiresAt = (result.expires_at ?? NaN) * 1000;
      if (
        typeof result.access_token !== 'string' ||
        result.access_token.length > 16384 ||
        !/^[A-Za-z0-9._~+/-]+=*$/.test(result.access_token) ||
        typeof result.token_type !== 'string' ||
        result.token_type.toLowerCase() !== 'bearer' ||
        !Number.isSafeInteger(expiresAt) ||
        expiresAt <= this.now() ||
        !result.id_token
      )
        throw new CognitoProtocolError('invalid-response');
      await this.validateIdToken(result.id_token, state.nonce);
      this.check(generation);
      if (expiresAt <= this.now())
        throw new CognitoProtocolError('invalid-response');
      return Object.freeze({ accessToken: result.access_token, expiresAt });
    } catch (error) {
      if (generation !== this.generation)
        throw new CognitoProtocolError('cancelled');
      if (error instanceof CognitoProtocolError) throw error;
      throw new CognitoProtocolError('invalid-response');
    } finally {
      if (this.activeCallback === generation) this.activeCallback = null;
    }
  }
}
