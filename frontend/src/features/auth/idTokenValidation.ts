import { createRemoteJWKSet, jwtVerify } from 'jose';
import { CognitoProtocolError } from './redirectStateStore';

/** Internal helper: caller must first validate trusted deployment configuration.
 * Keys never come from JWT headers. Not a standalone configuration validator. */
export function createIdTokenValidator(
  issuer: string,
  clientId: string,
  now: () => number,
) {
  const keys = createRemoteJWKSet(new URL(issuer + '/.well-known/jwks.json'), {
    timeoutDuration: 5000,
  });
  return async (token: string, nonce: string): Promise<void> => {
    try {
      if (typeof token !== 'string' || token.length > 16384 || !nonce)
        throw Error();
      const { payload } = await jwtVerify(token, keys, {
        algorithms: ['RS256'],
        issuer,
        audience: clientId,
        requiredClaims: [
          'iss',
          'aud',
          'sub',
          'exp',
          'iat',
          'nonce',
          'token_use',
        ],
        currentDate: new Date(now()),
      });
      const current = now() / 1000;
      if (
        !Number.isFinite(current) ||
        typeof payload.sub !== 'string' ||
        !payload.sub.trim() ||
        payload.sub.length > 256 ||
        payload.nonce !== nonce ||
        payload.token_use !== 'id' ||
        typeof payload.iat !== 'number' ||
        !Number.isFinite(payload.iat) ||
        typeof payload.exp !== 'number' ||
        !Number.isFinite(payload.exp) ||
        payload.iat > current ||
        payload.exp <= current ||
        payload.exp <= payload.iat ||
        (payload.azp !== undefined && payload.azp !== clientId) ||
        (Array.isArray(payload.aud) &&
          payload.aud.length > 1 &&
          payload.azp !== clientId)
      )
        throw Error();
    } catch {
      throw new CognitoProtocolError('invalid-response');
    }
  };
}
