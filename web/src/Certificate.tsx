import { useEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { Printer, X } from 'lucide-react';
import './certificate.css';
import QrCode from './QrCode';
import { certificateText, type CertificateAward, type Lang } from './recognitionUi';

export type CertificateProps = {
  award: CertificateAward;
  month: string; // 'YYYY-MM'
  direction: string; // 'higher_is_better' | 'lower_is_better'
  company: string;
  logo: string; // the company's driver-app logo as a data URL, or ''
  issuedAt?: string | null; // when the month was published (ISO); printed as the issue date in Saudi time
  verifyUrl?: string | null; // what the QR code opens (the public check page); no QR code without it
};

// A4 landscape, drawn at 96 dpi: 297 mm x 210 mm. The same markup is shown on screen (scaled to fit) and printed (CSS @page).
export const SHEET_WIDTH_PX = 1123;
export const SHEET_HEIGHT_PX = 794;

/** The certificate itself: no state, so it prints and renders the same everywhere. Arabic and English side by side. */
export function CertificateSheet({ award, month, direction, company, logo, issuedAt, verifyUrl }: CertificateProps) {
  const text = certificateText(award, month, direction, issuedAt);
  const showLogo = logo.startsWith('data:image/');
  return <div className={`nq-cert-sheet nq-cert-${text.tone}`} dir="ltr" data-testid="certificate">
    <div className="nq-cert-frame">
      <header className="nq-cert-head">
        {showLogo && <img className="nq-cert-logo" src={logo} alt="" />}
        {company && <div className="nq-cert-company" dir="auto">{company}</div>}
      </header>
      <div className="nq-cert-title">
        <span lang="ar" dir="rtl">شهادة تقدير</span>
        <span className="nq-cert-dot" aria-hidden="true">◆</span>
        <span lang="en" dir="ltr">Certificate of Appreciation</span>
      </div>
      <div className="nq-cert-seal" aria-hidden="true"><b>{text.tone === 'improved' ? '★' : award.rank}</b></div>
      <div className="nq-cert-heading">
        <div lang="ar" dir="rtl">{text.heading.ar}</div>
        <div lang="en" dir="ltr">{text.heading.en}</div>
      </div>
      <div className="nq-cert-given">
        <span lang="ar" dir="rtl">تُمنح هذه الشهادة إلى</span>
        <span className="nq-cert-dot" aria-hidden="true">◆</span>
        <span lang="en" dir="ltr">This certificate is awarded to</span>
      </div>
      <div className="nq-cert-name" dir="auto" style={{ fontSize: `${text.nameSize}px` }}>{award.name}</div>
      <div className="nq-cert-reason">
        <div lang="ar" dir="rtl">{text.reason.ar}</div>
        <div lang="en" dir="ltr">{text.reason.en}</div>
      </div>
      <div className="nq-cert-score">
        <span lang="ar" dir="rtl">{text.score.ar}</span>
        <span className="nq-cert-dot" aria-hidden="true">◆</span>
        <span lang="en" dir="ltr">{text.score.en}</span>
      </div>
      <footer className="nq-cert-foot">
        <div className="nq-cert-sign"><span className="nq-cert-line" /><small><span lang="ar" dir="rtl">مدير الأسطول</span> · <span lang="en" dir="ltr">Fleet manager</span></small></div>
        <div className="nq-cert-number">
          <small><span lang="ar" dir="rtl">رقم الشهادة</span> · <span lang="en" dir="ltr">Certificate no.</span></small>
          <strong dir="ltr">{text.number}</strong>
          {text.issued && <small className="nq-cert-issued"><span lang="ar" dir="rtl">{text.issued.ar}</span><span lang="en" dir="ltr">{text.issued.en}</span></small>}
          <small className="nq-cert-brand"><span lang="ar" dir="rtl">صدرت عبر نقاطي</span> · <span lang="en" dir="ltr">Issued through Nuqati</span></small>
        </div>
        {verifyUrl && <div className="nq-cert-qr">
          <QrCode text={verifyUrl} label={`${text.scan.en} / ${text.scan.ar}`} className="nq-cert-qr-code" />
          <small><span lang="ar" dir="rtl">{text.scan.ar}</span><span lang="en" dir="ltr">{text.scan.en}</span></small>
        </div>}
      </footer>
    </div>
  </div>;
}

/** The certificate in a dialog with a Print / Save as PDF button. Esc closes it; the page behind is hidden while printing. */
export default function CertificateDialog({ lang, onClose, ...sheet }: CertificateProps & { lang: Lang; onClose: () => void }) {
  const ar = lang === 'ar';
  const printButton = useRef<HTMLButtonElement | null>(null);
  const [scale, setScale] = useState(1);

  useEffect(() => {
    const before = document.activeElement as HTMLElement | null;
    printButton.current?.focus();
    const key = (event: KeyboardEvent) => { if (event.key === 'Escape') { event.stopPropagation(); onClose(); } };
    const fit = () => setScale(Math.min(1, Math.max(0.2, (window.innerWidth - 32) / SHEET_WIDTH_PX)));
    fit();
    document.addEventListener('keydown', key);
    window.addEventListener('resize', fit);
    return () => { document.removeEventListener('keydown', key); window.removeEventListener('resize', fit); before?.focus?.(); };
  }, []);

  return createPortal(<div className="nq-cert-overlay" role="dialog" aria-modal="true" aria-label={ar ? 'الشهادة' : 'Certificate'}>
    <div className="nq-cert-toolbar" dir={ar ? 'rtl' : 'ltr'}>
      <button type="button" className="primary" ref={printButton} onClick={() => window.print()}><Printer size={16} aria-hidden="true" /> {ar ? 'طباعة / حفظ PDF' : 'Print / Save as PDF'}</button>
      <button type="button" className="refresh" onClick={onClose}><X size={16} aria-hidden="true" /> {ar ? 'إغلاق' : 'Close'}</button>
      <small>{ar ? 'اختر "حفظ كملف PDF" في نافذة الطباعة. الورق A4 أفقي.' : 'Choose "Save as PDF" in the print window. Paper is A4 landscape.'}</small>
    </div>
    <div className="nq-cert-stage" style={{ width: SHEET_WIDTH_PX * scale, height: SHEET_HEIGHT_PX * scale }}>
      <div className="nq-cert-scaler" style={{ transform: `scale(${scale})` }}><CertificateSheet {...sheet} /></div>
    </div>
  </div>, document.body);
}
