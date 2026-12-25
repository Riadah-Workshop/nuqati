import QrCode from './QrCode';
import { qrTarget, storeLinks } from './appStores';

/** "Driver app" on the sign-in page: a QR code that opens Nuqati Driver on the App Store, and a link for each store. Plain links:
 *  the stores' badge artwork is not drawn (standing decision). */
export default function AppDownload({ lang }: { lang: string }) {
  const en = lang === 'en';
  const qr = qrTarget();
  return <div className="nq-app-download" role="group" aria-label={en ? 'Driver app' : 'تطبيق السائق'}>
    {qr && <a className="nq-app-download-qr" href={qr} target="_blank" rel="noopener noreferrer"><QrCode text={qr} label={en ? 'QR code: Nuqati Driver on the App Store' : 'رمز QR: نقاطي للسائق في App Store'} /></a>}
    <div className="nq-app-download-text">
      <strong>{en ? 'Driver app' : 'تطبيق السائق'}</strong>
      <span>{en ? 'Scan with the iPhone camera, or open a link:' : 'امسح الرمز بكاميرا الآيفون، أو افتح الرابط:'}</span>
      {storeLinks(lang).map(link => link.href
        ? <a key={link.store} href={link.href} target="_blank" rel="noopener noreferrer">{link.label}</a>
        : <span key={link.store} className="nq-app-download-soon">{link.label} · {link.note}</span>)}
    </div>
  </div>;
}
