import { describe, expect, it } from 'vitest';
import { inventoryQuantity } from '../src/utils/format';

describe('Inventory quantity display', () => {
  it.each([
    ['5000.0000', '5000.00'],
    ['3000.0000', '3000.00'],
    ['2000.0000', '2000.00'],
    ['0.0000', '0.00'],
    ['2.5000', '2.50'],
    ['3.1250', '3.125'],
    ['0.0001', '0.0001'],
    ['99999999.9999', '99999999.9999'],
    ['9007199254740993.0100', '9007199254740993.01'],
  ])('shows %s as %s without rounding', (saved, displayed) => {
    expect(inventoryQuantity(saved)).toBe(displayed);
  });
});
