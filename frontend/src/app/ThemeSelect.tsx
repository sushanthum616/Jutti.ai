import { useEffect, useState } from 'react';
import { SunMoon } from 'lucide-react';
import {
  applyTheme,
  readThemePreference,
  themeStorageKey,
  type ThemePreference,
} from './theme';

export default function ThemeSelect() {
  const [preference, setPreference] = useState(readThemePreference);
  useEffect(() => {
    applyTheme(preference);
    const media = window.matchMedia('(prefers-color-scheme: dark)');
    const updateSystem = () => applyTheme(preference);
    const syncStorage = (event: StorageEvent) => {
      if (event.key === themeStorageKey || event.key === null)
        setPreference(readThemePreference());
    };
    media.addEventListener('change', updateSystem);
    window.addEventListener('storage', syncStorage);
    return () => {
      media.removeEventListener('change', updateSystem);
      window.removeEventListener('storage', syncStorage);
    };
  }, [preference]);
  function change(value: ThemePreference) {
    setPreference(value);
    applyTheme(value);
    try {
      localStorage.setItem(themeStorageKey, value);
    } catch {
      /* The current session still supports themes when storage is unavailable. */
    }
  }
  return (
    <label className="theme-select" title="Choose your color theme">
      <SunMoon size={17} aria-hidden="true" />
      <span className="sr-only">Color theme</span>
      <select
        aria-label="Color theme"
        value={preference}
        onChange={(event) => change(event.target.value as ThemePreference)}
      >
        <option value="system">System</option>
        <option value="light">Light</option>
        <option value="dark">Dark</option>
      </select>
    </label>
  );
}
