import { beforeEach, describe, expect, it, vi } from 'vitest';
import {
  CognitoProtocolError,
  RedirectStateStore,
} from '../src/features/auth/redirectStateStore';

const slot = 'restropilot.cognito.pending.v1';
const ttl = 5 * 60 * 1000;
let clock: number;
let storage: Storage;
let store: RedirectStateStore;

beforeEach(() => {
  clock = 1000000;
  storage = window.sessionStorage;
  storage.clear();
  storage.setItem('unrelated', 'preserved');
  store = new RedirectStateStore(storage, () => clock);
});

describe('RedirectStateStore', () => {
  it('stores a single bounded envelope and lists its validated id', async () => {
    const id = 'a'.repeat(128);
    const value = 'v'.repeat(16384);
    await store.set(id, value);
    expect(JSON.parse(storage.getItem(slot)!)).toEqual({
      id,
      value,
      createdAt: clock,
    });
    expect(await store.get(id)).toBe(value);
    expect(await store.getAllKeys()).toEqual([id]);
  });

  it.each(['', 'a'.repeat(129), 'bad.id', 'bad/id', 'bad id', 'a\n'])(
    'rejects invalid id %j without replacing pending state',
    async (id) => {
      await store.set('valid_-09AZ', 'pending');
      await expect(store.set(id, 'value')).rejects.toMatchObject({
        kind: 'invalid-response',
      });
      expect(await store.get('valid_-09AZ')).toBe('pending');
    },
  );

  it.each(['', 'v'.repeat(16385)])(
    'rejects invalid value length',
    async (value) => {
      await expect(store.set('valid', value)).rejects.toMatchObject({
        kind: 'invalid-response',
      });
      expect(storage.getItem(slot)).toBeNull();
    },
  );

  it('consumes once even when removals are concurrent', async () => {
    await store.set('transaction', 'pending');
    expect(
      await Promise.all([
        store.remove('transaction'),
        store.remove('transaction'),
      ]),
    ).toEqual(['pending', null]);
    expect(await store.get('transaction')).toBeNull();
    expect(await store.remove('transaction')).toBeNull();
    expect(await store.getAllKeys()).toEqual([]);
  });

  it('removes synchronously before its promise resolves', async () => {
    await store.set('transaction', 'pending');
    const removed = store.remove('transaction');
    expect(storage.getItem(slot)).toBeNull();
    expect(await removed).toBe('pending');
  });

  it('replaces the previous transaction and preserves a newer one on wrong ids', async () => {
    await store.set('old', 'old-value');
    await store.set('new', 'new-value');
    expect(await store.get('old')).toBeNull();
    expect(await store.remove('old')).toBeNull();
    expect(await store.remove('../invalid')).toBeNull();
    expect(await store.getAllKeys()).toEqual(['new']);
    expect(await store.remove('new')).toBe('new-value');
  });

  it('allows the transaction just before expiry and clears at the deadline', async () => {
    await store.set('transaction', 'pending');
    clock += ttl - 1;
    expect(await store.get('transaction')).toBe('pending');
    clock += 1;
    expect(await store.remove('transaction')).toBeNull();
    expect(storage.getItem(slot)).toBeNull();
  });

  it('checks expiry when enumerating keys', async () => {
    await store.set('transaction', 'pending');
    clock += ttl + 1;
    expect(await store.getAllKeys()).toEqual([]);
    expect(storage.getItem(slot)).toBeNull();
  });

  it.each([
    'malformed',
    'null',
    '[]',
    '{}',
    JSON.stringify({ id: 'ok', value: 'v' }),
    JSON.stringify({ id: 'bad/id', value: 'v', createdAt: 1000000 }),
    JSON.stringify({ id: 'ok', value: '', createdAt: 1000000 }),
    JSON.stringify({ id: 'ok', value: 'v'.repeat(16385), createdAt: 1000000 }),
    JSON.stringify({ id: 'ok', value: 'v', createdAt: '1000000' }),
    '{"id":"ok","value":"v","createdAt":1e999}',
    JSON.stringify({ id: 'ok', value: 'v', createdAt: 1000001 }),
    JSON.stringify({ id: 'ok', value: 'v', createdAt: 1000000, extra: true }),
  ])('clears malformed or future envelopes', async (raw) => {
    storage.setItem(slot, raw);
    expect(await store.get('ok')).toBeNull();
    expect(storage.getItem(slot)).toBeNull();
    expect(storage.getItem('unrelated')).toBe('preserved');
  });

  it.each([NaN, Infinity, -Infinity])(
    'rejects a nonfinite clock',
    async (now) => {
      await store.set('transaction', 'pending');
      clock = now;
      await expect(store.set('other', 'value')).rejects.toMatchObject({
        kind: 'unavailable',
      });
      await expect(store.get('transaction')).rejects.toMatchObject({
        kind: 'unavailable',
      });
    },
  );

  it('sanitizes a throwing clock', async () => {
    const broken = new RedirectStateStore(storage, () => {
      throw new Error('private');
    });
    await expect(broken.set('transaction', 'pending')).rejects.toMatchObject({
      kind: 'unavailable',
    });
    await expect(broken.set('transaction', 'pending')).rejects.not.toThrow(
      'private',
    );
  });

  it.each(['getItem', 'setItem', 'removeItem'] as const)(
    'sanitizes denied %s access',
    async (method) => {
      await store.set('transaction', 'pending');
      const denied = {
        getItem: (key: string) => storage.getItem(key),
        setItem: (key: string, value: string) => storage.setItem(key, value),
        removeItem: (key: string) => storage.removeItem(key),
      };
      denied[method] = vi.fn(() => {
        throw new Error('private storage detail');
      });
      const broken = new RedirectStateStore(
        denied as unknown as Storage,
        () => clock,
      );
      const action = () =>
        method === 'setItem'
          ? broken.set('transaction', 'new')
          : method === 'getItem'
            ? broken.get('transaction')
            : broken.remove('transaction');
      await expect(action()).rejects.toMatchObject({ kind: 'unavailable' });
      await expect(action()).rejects.not.toThrow('private');
      if (method === 'removeItem') {
        expect(() => broken.clear()).toThrow(CognitoProtocolError);
      }
    },
  );

  it('clears only its own slot', async () => {
    await store.set('transaction', 'pending');
    store.clear();
    expect(storage.getItem(slot)).toBeNull();
    expect(storage.getItem('unrelated')).toBe('preserved');
    expect(storage.length).toBe(1);
  });

  it.each(['invalid-response', 'unavailable', 'cancelled'] as const)(
    'provides a fixed sanitized %s error',
    (kind) => {
      const error = new CognitoProtocolError(kind);
      expect(error).toBeInstanceOf(Error);
      expect(error.kind).toBe(kind);
      expect(error.name).toBe('CognitoProtocolError');
      expect(error.message).toBe(
        {
          'invalid-response': 'The sign-in response is invalid.',
          unavailable: 'Sign-in is temporarily unavailable.',
          cancelled: 'Sign-in was cancelled.',
        }[kind],
      );
    },
  );
});
