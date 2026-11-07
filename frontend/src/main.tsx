import '@fontsource-variable/dm-sans';
import '@fontsource-variable/manrope';
import React from 'react';
import ReactDOM from 'react-dom/client';
import App from './app/App';
import './app/tailwind.css';
import './app/styles.css';
import './app/product-ui.css';
import './app/reference-ui.css';
import './app/workspace-depth.css';
import './app/chat-focus.css';
import { applyTheme, readThemePreference } from './app/theme';
applyTheme(readThemePreference());
ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>,
);
