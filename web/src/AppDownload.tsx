import badge from './app-store-badge.svg';
import { storeLinks } from './appStores';

/** "Driver app" on the sign-in page: Apple's "Download on the App Store" badge, which opens Nuqati Driver on the App Store, and a
 *  quiet line for a store that has no address yet. The badge is Apple's own artwork (app-store-badge.svg), unchanged: Apple's rules
 *  ask for it as supplied, at least 40px high, with clear space around it. */
export default function AppDownload({ lang }: { lang: string }) {
  const en = lang === 'en';
  const links = storeLinks(lang);
  const apple = links.find(link => link.store === 'apple' && link.href);
  const others = links.filter(link => link !== apple);
  return <div className="nq-app-download" role="group" aria-label={en ? 'Driver app' : 'تطبيق السائق'}>
    <div className="nq-app-download-text">
      <strong>{en ? 'Driver app' : 'تطبيق السائق'}</strong>
      <span>{en ? 'Nuqati Driver for iPhone' : 'نقاطي للسائق على الآيفون'}</span>
    </div>
    {apple && <a className="nq-app-download-badge" href={apple.href!} target="_blank" rel="noopener noreferrer"><img src={badge} width="132" height="44" alt={en ? 'Download Nuqati Driver on the App Store' : 'حمّل نقاطي للسائق من App Store'} /></a>}
    {others.map(link => link.href
      ? <a key={link.store} className="nq-app-download-more" href={link.href} target="_blank" rel="noopener noreferrer">{link.label}</a>
      : <span key={link.store} className="nq-app-download-more nq-app-download-soon">{link.label} · {link.note}</span>)}
  </div>;
}
