import React from 'react';
import ReactDOM from 'react-dom/client';
import '@fontsource-variable/recursive/full.css';
import '@fontsource/noto-nastaliq-urdu/600.css';
// one display face per theme
import '@fontsource/orbitron/700.css';
import '@fontsource/bungee/400.css';
import '@fontsource/kalam/700.css';
import '@fontsource/fraunces/600.css';
import '@fontsource/instrument-serif/400-italic.css';
import '@fontsource/cinzel/700.css';
import App from './App';
import AuthGate from './components/AuthGate';
import './index.css';

const root = ReactDOM.createRoot(document.getElementById('root'));
root.render(
  <React.StrictMode>
    <AuthGate>
      <App />
    </AuthGate>
  </React.StrictMode>
);
