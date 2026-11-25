import type { MenuItem } from './shortageApi';

/** Saved menu name, or a visible placeholder for a blank one. */
export const menuName = (m: MenuItem) =>
  m.name.trim() ? m.name : 'Name not recorded';
