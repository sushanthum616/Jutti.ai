import { describe, expect, it } from 'vitest';
import { dataSourceNote } from '../src/app/dataSourceNote';

describe('dataSourceNote', () => {
  it('labels a signed-in account page as verified backend data, not demo', () => {
    expect(dataSourceNote('/account', true)).toBe(
      'Signed-in account · Verified by your backend',
    );
    expect(dataSourceNote('/dashboard', true)).toBe(
      'Signed-in account · Verified by your backend',
    );
  });

  it('labels a signed-out account page as showing no account data', () => {
    expect(dataSourceNote('/account', false)).toBe(
      'Not signed in · No account data shown',
    );
  });

  it('keeps the existing notes for live and demo pages', () => {
    expect(dataSourceNote('/inventory/live')).toBe(
      'Saved backend records · Read-only · No demo fallback',
    );
    expect(dataSourceNote('/forecast')).toBe(
      'Supplied datasets · Historical evaluation',
    );
  });
});
