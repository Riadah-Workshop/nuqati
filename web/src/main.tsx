import React from 'react'; import { createRoot } from 'react-dom/client'; import App from './App'; import './styles.css'; import './nuqati-premium.css'; import './nuqati-reference.css'; import './vehicle-editor.css'; import './nuqati-shell.css'; import './nuqati-system.css'; import './live-tracking.css'; import './appearance.css';
import { installCompanyScope } from './companyScope';
installCompanyScope(); createRoot(document.getElementById('root')!).render(<React.StrictMode><App /></React.StrictMode>);
