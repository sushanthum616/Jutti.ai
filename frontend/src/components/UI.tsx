import { useEffect, useRef, type ReactNode } from 'react';
import {
  AlertCircle,
  ArrowDownLeft,
  ArrowUpRight,
  ArrowRight,
  Inbox,
  RefreshCw,
  X,
  Search,
} from 'lucide-react';
import { Link } from 'react-router-dom';
import type { Dashboard } from '../types/contracts';
export function PageHeading({
  eyebrow,
  title,
  description,
  action,
}: {
  eyebrow: string;
  title: string;
  description: string;
  action?: ReactNode;
}) {
  return (
    <div className="page-heading">
      <div>
        <div className="eyebrow">{eyebrow}</div>
        <h1>{title}</h1>
        <p>{description}</p>
      </div>
      {action}
    </div>
  );
}
export function Panel({
  title,
  subtitle,
  action,
  children,
  className = '',
}: {
  title: string;
  subtitle?: string;
  action?: ReactNode;
  children: ReactNode;
  className?: string;
}) {
  return (
    <section className={`panel ${className}`}>
      <div className="panel-heading">
        <div>
          <h2>{title}</h2>
          {subtitle && <p>{subtitle}</p>}
        </div>
        {action}
      </div>
      {children}
    </section>
  );
}
export function Badge({
  children,
  tone = 'neutral',
}: {
  children: ReactNode;
  tone?: 'success' | 'warning' | 'danger' | 'neutral' | 'coral';
}) {
  return (
    <span className={`badge ${tone}`}>
      <span className="badge-dot" />
      {children}
    </span>
  );
}
export function StatusBadge({ status }: { status: string }) {
  return (
    <Badge
      tone={
        ['Healthy', 'Completed', 'Star', 'approved'].includes(status)
          ? 'success'
          : ['Critical', 'Cancelled', 'dismissed'].includes(status)
            ? 'danger'
            : ['Low stock', 'Preparing', 'Opportunity', 'pending'].includes(
                  status,
                )
              ? 'warning'
              : 'neutral'
      }
    >
      {status}
    </Badge>
  );
}
export function MetricCards({ metrics }: { metrics: Dashboard['metrics'] }) {
  return (
    <div className="metrics">
      {metrics.map((m, i) => (
        <article className="metric" key={m.label}>
          <div className="metric-label">
            {m.label}
            <span className="metric-number">0{i + 1}</span>
          </div>
          <div className="metric-value">{m.value}</div>
          <div className="metric-bottom">
            <span
              className={m.positive ? 'change positive' : 'change negative'}
            >
              {m.direction === 'up' ? (
                <ArrowUpRight size={13} />
              ) : (
                <ArrowDownLeft size={13} />
              )}{' '}
              {m.change}
            </span>
            <span>vs. previous period</span>
          </div>
        </article>
      ))}
    </div>
  );
}
export function ResourceState({
  loading,
  error,
  retry,
  empty = false,
  emptyTitle = 'Nothing here yet',
  emptyDescription = 'Data will appear here when it is available.',
}: {
  loading: boolean;
  error: string | null;
  retry: () => void;
  empty?: boolean;
  emptyTitle?: string;
  emptyDescription?: string;
}) {
  if (loading)
    return (
      <div className="skeleton-grid" role="status" aria-label="Loading data">
        <span className="sr-only">Loading data…</span>
        {[1, 2, 3, 4].map((i) => (
          <div className="skeleton" key={i} />
        ))}
      </div>
    );
  if (error)
    return (
      <div className="state-box" role="alert">
        <AlertCircle size={30} />
        <h2>We couldn’t load this view</h2>
        <p>{error}</p>
        <button className="button" onClick={retry}>
          <RefreshCw size={15} />
          Try again
        </button>
      </div>
    );
  if (empty)
    return (
      <div className="state-box">
        <Inbox size={30} />
        <h2>{emptyTitle}</h2>
        <p>{emptyDescription}</p>
      </div>
    );
  return null;
}
export function TextLink({
  to,
  children,
}: {
  to: string;
  children: ReactNode;
}) {
  return (
    <Link className="text-link" to={to}>
      {children}
      <ArrowRight size={14} />
    </Link>
  );
}
export function SearchInput({
  value,
  onChange,
  placeholder = 'Search…',
  label = 'Search',
}: {
  value: string;
  onChange: (value: string) => void;
  placeholder?: string;
  label?: string;
}) {
  return (
    <label className="search-input">
      <Search size={16} />
      <span className="sr-only">{label}</span>
      <input
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder={placeholder}
      />
      {value && (
        <button aria-label="Clear search" onClick={() => onChange('')}>
          <X size={14} />
        </button>
      )}
    </label>
  );
}
export function Modal({
  title,
  children,
  onClose,
  wide = false,
  className = '',
}: {
  title: string;
  children: ReactNode;
  onClose: () => void;
  wide?: boolean;
  className?: string;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const dialog = ref.current;
    const previous = document.activeElement as HTMLElement | null;
    dialog?.showModal();
    const prior = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    return () => {
      dialog?.close();
      document.body.style.overflow = prior;
      previous?.focus();
    };
  }, []);
  return (
    <dialog
      ref={ref}
      className={`modal ${wide ? 'wide' : ''} ${className}`}
      onCancel={(e) => {
        e.preventDefault();
        onClose();
      }}
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
      aria-labelledby="modal-title"
    >
      <div className="modal-heading">
        <h2 id="modal-title">{title}</h2>
        <button
          className="icon-button"
          aria-label="Close dialog"
          onClick={onClose}
        >
          <X size={20} />
        </button>
      </div>
      {children}
    </dialog>
  );
}
export function FoodMark({
  name,
  color,
  size = 'normal',
}: {
  name: string;
  color: string;
  size?: string;
}) {
  return (
    <span
      aria-hidden="true"
      className={`food-mark ${size}`}
      style={{ background: color }}
    >
      <span>
        {name.includes('Pizza')
          ? '◒'
          : name.includes('Pasta')
            ? '≋'
            : name.includes('Salad')
              ? '✳'
              : name.includes('Salmon')
                ? '◈'
                : name.includes('Tiramisu')
                  ? '▤'
                  : '☰'}
      </span>
    </span>
  );
}
