import type { StateStore } from 'oidc-client-ts';

type ProtocolErrorKind = 'invalid-response' | 'unavailable' | 'cancelled';

const messages: Record<ProtocolErrorKind, string> = {
  'invalid-response': 'The sign-in response is invalid.',
  unavailable: 'Sign-in is temporarily unavailable.',
  cancelled: 'Sign-in was cancelled.',
};

export class CognitoProtocolError extends Error {
  constructor(public readonly kind: ProtocolErrorKind) {
    super(messages[kind]);
    this.name = 'CognitoProtocolError';
  }
}

const SLOT = 'restropilot.cognito.pending.v1';
const TTL_MS = 5 * 60 * 1000;
const validId = (id: unknown): id is string =>
  typeof id === 'string' && /^[A-Za-z0-9_-]{1,128}$/.test(id);
const validValue = (value: unknown): value is string =>
  typeof value === 'string' && value.length > 0 && value.length <= 16384;

type PendingState = { id: string; value: string; createdAt: number };

export class RedirectStateStore implements StateStore {
  constructor(
    private readonly storage: Storage,
    private readonly now: () => number = Date.now,
  ) {}

  async set(id: string, value: string): Promise<void> {
    const createdAt = this.time();
    if (!validId(id) || !validValue(value)) {
      throw new CognitoProtocolError('invalid-response');
    }
    this.access(() =>
      this.storage.setItem(SLOT, JSON.stringify({ id, value, createdAt })),
    );
  }

  async get(id: string): Promise<string | null> {
    const pending = this.read();
    return pending?.id === id ? pending.value : null;
  }

  async remove(id: string): Promise<string | null> {
    // No await between reading and consuming: concurrent callers cannot replay it.
    const pending = this.read();
    if (pending?.id !== id) return null;
    this.clear();
    return pending.value;
  }

  async getAllKeys(): Promise<string[]> {
    const pending = this.read();
    return pending ? [pending.id] : [];
  }

  clear(): void {
    this.access(() => this.storage.removeItem(SLOT));
  }

  private time(): number {
    const now = this.access(this.now);
    if (!Number.isFinite(now)) throw new CognitoProtocolError('unavailable');
    return now;
  }

  private read(): PendingState | null {
    const raw = this.access(() => this.storage.getItem(SLOT));
    if (raw === null) return null;
    const now = this.time();
    let pending: unknown;
    try {
      pending = JSON.parse(raw);
    } catch {
      this.clear();
      return null;
    }
    if (
      typeof pending !== 'object' ||
      pending === null ||
      Array.isArray(pending) ||
      Object.keys(pending).length !== 3 ||
      !('id' in pending) ||
      !validId(pending.id) ||
      !('value' in pending) ||
      !validValue(pending.value) ||
      !('createdAt' in pending) ||
      typeof pending.createdAt !== 'number' ||
      !Number.isFinite(pending.createdAt) ||
      pending.createdAt > now ||
      now - pending.createdAt >= TTL_MS
    ) {
      this.clear();
      return null;
    }
    return pending as PendingState;
  }

  private access<T>(operation: () => T): T {
    try {
      return operation();
    } catch {
      throw new CognitoProtocolError('unavailable');
    }
  }
}
