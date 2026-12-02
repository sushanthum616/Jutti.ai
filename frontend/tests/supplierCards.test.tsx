import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { SupplierCards } from '../src/features/assistant/SupplierCards';
import { assistantSchema, type Product } from '../src/types/contracts';

const RICE: Product = {
  supplier: 'webstaurantstore.com',
  title: 'Royal Sella Basmati Rice - 20 lb.',
  url: 'https://www.webstaurantstore.com/rice.html',
  price: '$27.11/Bag',
  image_url: 'https://www.webstaurantstore.com/images/products/medium/2/b.jpg',
};

describe('SupplierCards', () => {
  it('shows photo, title, store and price, opening the page in a new tab', () => {
    render(<SupplierCards products={[RICE]} />);

    const link = screen.getByRole('link', { name: /Royal Sella Basmati/ });
    expect(link).toHaveAttribute('href', RICE.url);
    expect(link).toHaveAttribute('target', '_blank');
    expect(link).toHaveAttribute('rel', 'noopener noreferrer');
    const photo = screen.getByRole('img', { name: RICE.title });
    expect(photo).toHaveAttribute('src', RICE.image_url);
    expect(photo).toHaveAttribute('referrerpolicy', 'no-referrer');
    expect(screen.getByText('$27.11/Bag')).toBeInTheDocument();
    expect(screen.getByText('webstaurantstore.com')).toBeInTheDocument();
  });

  it('says the price is not listed and falls back to an icon without a photo', () => {
    render(
      <SupplierCards products={[{ ...RICE, price: null, image_url: null }]} />,
    );

    expect(screen.getByText('Price not listed')).toBeInTheDocument();
    expect(screen.queryByRole('img')).not.toBeInTheDocument();
  });

  it('replaces a photo that fails to load', () => {
    render(<SupplierCards products={[RICE]} />);

    fireEvent.error(screen.getByRole('img', { name: RICE.title }));

    expect(screen.queryByRole('img')).not.toBeInTheDocument();
  });

  it('renders nothing for an answer without products', () => {
    const { container } = render(<SupplierCards products={[]} />);

    expect(container).toBeEmptyDOMElement();
  });
});

describe('product contract', () => {
  const base = {
    run_id: 'r',
    answer: 'a',
    generated_at: '2026-12-02T00:00:00Z',
    evidence: [],
    recommendation: null,
  };

  it('accepts answers without products (older agents)', () => {
    expect(assistantSchema.safeParse(base).success).toBe(true);
  });

  it('rejects script links and photos that are not https', () => {
    const bad = [
      { ...RICE, url: 'javascript:alert(1)' },
      { ...RICE, image_url: 'http://example.com/a.jpg' },
      { ...RICE, image_url: 'data:image/png;base64,AAAA' },
    ];
    for (const product of bad) {
      expect(
        assistantSchema.safeParse({ ...base, products: [product] }).success,
      ).toBe(false);
    }
    expect(
      assistantSchema.safeParse({ ...base, products: [RICE] }).success,
    ).toBe(true);
  });
});
