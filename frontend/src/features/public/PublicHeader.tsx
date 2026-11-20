import { UtensilsCrossed } from 'lucide-react';
import { Link } from 'react-router-dom';
import ThemeSelect from '../../app/ThemeSelect';
import './public.css';

export default function PublicHeader() {
  return (
    <header className="public-header">
      <Link to="/" className="public-brand" aria-label="RestroPilot home">
        <span className="brand-icon">
          <UtensilsCrossed size={21} aria-hidden="true" />
        </span>
        <span>
          restro<span className="brand-light">pilot</span>
          <span className="brand-dot">.</span>
        </span>
      </Link>
      <nav className="public-nav" aria-label="About RestroPilot">
        <a href="/#what-we-do">What we do</a>
        <a href="/#how-it-helps">How it helps</a>
        <Link to="/login">Sign in</Link>
        <Link to="/register">Create account</Link>
      </nav>
      <ThemeSelect />
    </header>
  );
}
