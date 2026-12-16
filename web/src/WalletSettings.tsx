// Companies → Wallet cards (December 2026, the owner: "Wallet in Companies in its own tab, organised, with a settings page inside
// it"). Two tiles say at a glance whether each wallet is on; the side list opens the settings of one. What each company's card
// shows stays with the company (Workshop Requests → Wallet card).
import { useState } from 'react';
import { Apple, Smartphone } from 'lucide-react';
import WalletCardSetup from './WalletCardSetup';
import GoogleWalletSetup from './GoogleWalletSetup';
import { statusLine, type WalletStatus } from './walletCardUi';
import { googleStatusLine, type GoogleWalletStatus } from './googleWalletUi';
import './company-features.css';
import './wallet-settings.css';

type Lang = 'en' | 'ar';
type Request = (path: string, options?: RequestInit) => Promise<any>;
type Which = 'apple' | 'google';

export default function WalletSettings({ lang, request, onOpenCardContent }: { lang: Lang; request: Request; onOpenCardContent?: () => void }) {
  const en = lang === 'en';
  const [which, setWhich] = useState<Which>('apple');
  const [apple, setApple] = useState<WalletStatus | null>(null);
  const [google, setGoogle] = useState<GoogleWalletStatus | null>(null);
  const tiles: [Which, typeof Apple, string, string, boolean | null, string][] = [
    ['apple', Apple, en ? 'Apple Wallet' : 'محفظة Apple', en ? 'iPhone drivers' : 'سائقو الآيفون', apple ? apple.ready : null, apple ? statusLine(apple, lang) : ''],
    ['google', Smartphone, en ? 'Google Wallet' : 'محفظة Google', en ? 'Android drivers' : 'سائقو أندرويد', google ? google.ready : null, google ? googleStatusLine(google, lang) : ''],
  ];
  return <div className="nq-ws">
    <header className="nq-ws-head"><div><h3>{en ? 'Wallet cards' : 'بطاقات المحفظة'}</h3>
      <p>{en ? 'Set up once for the whole platform. Each company then chooses what its drivers\' card shows.' : 'تُضبط مرة واحدة للمنصة كلها، ثم تختار كل شركة ما تعرضه بطاقة سائقيها.'}</p></div>
      {onOpenCardContent && <button type="button" className="refresh" onClick={onOpenCardContent}>{en ? 'What the card shows (per company)' : 'ما تعرضه البطاقة (لكل شركة)'}</button>}</header>
    <div className="nq-ws-body">
      <nav className="nq-ws-nav" role="tablist" aria-label={en ? 'Wallet settings' : 'إعدادات المحفظة'}>
        {tiles.map(([id, Icon, name, who, ready, line]) => <button key={id} type="button" role="tab" aria-selected={which === id} className={which === id ? 'is-on' : ''} onClick={() => setWhich(id)}>
          <Icon size={20} aria-hidden="true"/>
          <span><b>{name}</b><small>{who}</small></span>
          <i className={`nq-ws-pill ${ready === null ? 'is-wait' : ready ? 'is-ready' : 'is-off'}`} title={line}>{ready === null ? '…' : ready ? (en ? 'On' : 'مفعّلة') : (en ? 'Not set up' : 'غير مضبوطة')}</i>
        </button>)}
      </nav>
      <div className="nq-ws-panel">
        {/* both stay mounted so the two tiles always know their state */}
        <div hidden={which !== 'apple'}><WalletCardSetup lang={lang} request={request} page onStatus={setApple}/></div>
        <div hidden={which !== 'google'}><GoogleWalletSetup lang={lang} request={request} page onStatus={setGoogle}/></div>
      </div>
    </div>
  </div>;
}
