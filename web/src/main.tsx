import React from 'react'; import { createRoot } from 'react-dom/client'; import App from './App'; import './styles.css'; import './nuqati-premium.css'; import './nuqati-reference.css'; import './vehicle-editor.css'; import './nuqati-shell.css'; import './nuqati-system.css'; import './live-tracking.css'; import './sign-in.css'; import './appearance.css';
import { installCompanyScope } from './companyScope';
import SharedLocation from './SharedLocation'; import { shareSecretFrom } from './locationShareUi';
// A shared location link (/share/<secret>) is a page of its own for anyone, without signing in (17 December 2026).
installCompanyScope();
const shareSecret = shareSecretFrom(window.location.pathname);
createRoot(document.getElementById('root')!).render(<React.StrictMode>{shareSecret ? <SharedLocation secret={shareSecret} /> : <App />}</React.StrictMode>);
