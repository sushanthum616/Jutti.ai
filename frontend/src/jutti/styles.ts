/**
 * Side-effect import that loads the JUTTI.AI foundation CSS in a fixed order:
 * tokens (custom properties), motion (keyframes + @supports / reduced-transparency /
 * reduced-motion fallbacks), then the .jt-root isolation reset.
 * Every component module imports this before its own CSS, so component rules always
 * come after the reset in the cascade, whichever component is imported first.
 */
import './tokens.css';
import './motion.css';
import './base.css';
