import { useState } from 'react';
import { Icon } from './icons';
import type { Product } from '../../types/contracts';
import './supplierCards.css';

/**
 * One supplier product from the public web. The agent builds these in code: the
 * price is shown only when the page itself shows it, and the photo comes from
 * that page or its store. A photo that fails to load falls back to an icon.
 */
function ProductPhoto({ src, title }: { src: string | null; title: string }) {
  const [failed, setFailed] = useState(false);
  if (!src || failed) {
    return (
      <span className="jt-supplier-card__photo jt-supplier-card__photo--none">
        <Icon name="box" size={22} strokeWidth={1.6} />
      </span>
    );
  }
  return (
    <img
      className="jt-supplier-card__photo"
      src={src}
      alt={title}
      loading="lazy"
      // Third-party store images: don't tell the store which page asked.
      referrerPolicy="no-referrer"
      onError={() => setFailed(true)}
    />
  );
}

export function SupplierCards({ products }: { products: Product[] }) {
  if (!products.length) return null;
  return (
    <section className="jt-supplier" aria-label="Supplier products">
      <ul className="jt-supplier__list">
        {products.map((product) => (
          <li key={product.url} className="jt-supplier-card">
            <a
              className="jt-supplier-card__link"
              href={product.url}
              target="_blank"
              rel="noopener noreferrer"
            >
              <ProductPhoto src={product.image_url} title={product.title} />
              <span className="jt-supplier-card__text">
                <span className="jt-supplier-card__title">{product.title}</span>
                <span className="jt-supplier-card__store">
                  {product.supplier}
                </span>
                {product.price ? (
                  <strong className="jt-supplier-card__price">
                    {product.price}
                  </strong>
                ) : (
                  <span className="jt-supplier-card__price jt-supplier-card__price--none">
                    Price not listed
                  </span>
                )}
              </span>
            </a>
          </li>
        ))}
      </ul>
      <p className="jt-supplier__note">
        Public web pages, not verified. Confirm with the supplier before
        ordering.
      </p>
    </section>
  );
}
