// Apple Wallet card setup for the Super Admin, without a Mac: the server makes the signing request, Apple makes the certificate,
// and the certificate is uploaded here. Words and rules: walletCardUi.ts.
import { useEffect, useState } from 'react';
import { APPLE_CERTIFICATES_URL, STEPS, type WalletStatus, certificateBody, expiryWarning, fromDataUrl, needsIntermediate, readStatus, statusLine } from './walletCardUi';
import './company-features.css';

type Lang = 'en' | 'ar';
type Request = (path: string, options?: RequestInit) => Promise<any>;

function readFile(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(fromDataUrl(String(reader.result || '')));
    reader.onerror = () => reject(new Error('The file could not be read'));
    reader.readAsDataURL(file);
  });
}

function saveTextFile(name: string, text: string) {
  const url = URL.createObjectURL(new Blob([text], { type: 'application/pkcs10' }));
  const link = document.createElement('a');
  link.href = url; link.download = name; document.body.appendChild(link); link.click(); link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export default function WalletCardSetup({ lang, request, page = false, onStatus }: { lang: Lang; request: Request; page?: boolean; onStatus?: (status: WalletStatus) => void }) {
  const en = lang === 'en';
  const [status, setStatus] = useState<WalletStatus | null>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => { if (status) onStatus?.(status); }, [status]);
  const [note, setNote] = useState('');
  const [error, setError] = useState('');
  const [certificate, setCertificate] = useState<File | null>(null);
  const [intermediate, setIntermediate] = useState<File | null>(null);
  const [askIntermediate, setAskIntermediate] = useState(false);
  useEffect(() => { request('/api/v1/admin/wallet-card').then(r => setStatus(readStatus(r))).catch(reason => setError(String(reason))); }, []);
  async function run(work: () => Promise<void>) { setBusy(true); setNote(''); setError(''); try { await work(); } catch (reason) { setError(String(reason)); if (needsIntermediate(String(reason))) setAskIntermediate(true); } finally { setBusy(false); } }
  const createRequest = () => run(async () => {
    if (status?.has_request && !window.confirm(en ? 'A new request replaces the earlier one, and the certificate made from it. Continue?' : 'الطلب الجديد يستبدل السابق والشهادة الصادرة منه. هل تريد المتابعة؟')) return;
    const made = await request('/api/v1/admin/wallet-card/request', { method: 'POST' });
    saveTextFile(String(made.filename || 'nuqati-pass.certSigningRequest'), String(made.request_pem || ''));
    setStatus(readStatus(made));
    setNote(en ? 'The request file was saved to this device. Upload it at Apple (step 2).' : 'حُفظ ملف الطلب على هذا الجهاز. ارفعه في Apple (الخطوة 2).');
  });
  const upload = () => run(async () => {
    if (!certificate) return;
    const body = certificateBody(await readFile(certificate), intermediate ? await readFile(intermediate) : '');
    setStatus(readStatus(await request('/api/v1/admin/wallet-card/certificate', { method: 'PUT', body: JSON.stringify(body) })));
    setCertificate(null); setIntermediate(null); setAskIntermediate(false);
    setNote(en ? 'The wallet card is on. Drivers on iPhone now see "My card in Apple Wallet" in Settings.' : 'بطاقة المحفظة مفعّلة. يرى سائقو الآيفون الآن «بطاقتي في محفظة Apple» في الإعدادات.');
  });
  const forget = () => run(async () => {
    if (!window.confirm(en ? 'Switch the wallet card off and forget the certificate? Cards already in Wallet stay, but no new ones are made.' : 'إيقاف بطاقة المحفظة ونسيان الشهادة؟ تبقى البطاقات الموجودة لكن لا تُصدر بطاقات جديدة.')) return;
    setStatus(readStatus(await request('/api/v1/admin/wallet-card', { method: 'DELETE' })));
  });
  const fromServer = status?.source === 'environment';
  const Shell = page ? 'section' : 'details';
  return <Shell className={'panel nq-cf nq-wc' + (page ? ' is-page' : '')}>{page ? <header className="nq-wc-head"><strong>{en ? 'Apple Wallet card' : 'بطاقة محفظة Apple'}</strong>{status && <span> · {statusLine(status, lang)}</span>}</header> : <summary><strong>{en ? 'Apple Wallet card' : 'بطاقة محفظة Apple'}</strong>{status && <span> · {statusLine(status, lang)}</span>}</summary>}
    {status && expiryWarning(status, new Date(), lang) && <p role="alert" className="nq-cf-error">{expiryWarning(status, new Date(), lang)}</p>}
    {status?.problem && <p role="alert" className="nq-cf-error">{status.problem}</p>}
    {status && !fromServer && <>
      <ol className="nq-wc-steps">{STEPS[lang].map((text, index) => <li key={index}>{text}{index === 1 && <> <a href={APPLE_CERTIFICATES_URL} target="_blank" rel="noreferrer">{en ? 'Open Apple\'s page' : 'افتح صفحة Apple'}</a></>}</li>)}</ol>
      <div className="nq-wc-actions">
        <button type="button" className={status.has_request ? '' : 'primary'} disabled={busy} onClick={createRequest}>{status.has_request ? (en ? 'Create a new signing request' : 'إنشاء طلب توقيع جديد') : (en ? 'Create signing request' : 'إنشاء طلب التوقيع')}</button>
        {status.has_request && <label>{en ? 'Apple\'s certificate (.cer)' : 'شهادة Apple (‎.cer)'}<input type="file" accept=".cer,.crt,.pem,application/x-x509-ca-cert,application/pkix-cert" disabled={busy} onChange={e => setCertificate(e.target.files?.[0] || null)}/></label>}
        {status.has_request && askIntermediate && <label>{en ? 'Apple\'s intermediate certificate (WWDR G4, .cer)' : 'شهادة Apple الوسيطة (WWDR G4)'}<input type="file" accept=".cer,.crt,.pem" disabled={busy} onChange={e => setIntermediate(e.target.files?.[0] || null)}/></label>}
        {status.has_request && <button type="button" className="primary" disabled={busy || !certificate} onClick={upload}>{busy ? (en ? 'Working…' : 'جارٍ العمل…') : (en ? 'Upload certificate' : 'رفع الشهادة')}</button>}
        {(status.has_request || status.ready) && <button type="button" disabled={busy} onClick={forget}>{en ? 'Switch off and forget' : 'إيقاف ونسيان'}</button>}
      </div>
      <p className="nq-wc-hint">{en ? 'The private key is made on the server and never leaves it. The workshop welcome uses your Geofence Location zones of type "workshop".' : 'يُنشأ المفتاح الخاص على الخادم ولا يغادره. ترحيب الورشة يستخدم مناطق «الورشة» في مواقع السياج الجغرافي.'}</p>
    </>}
    {note && <p role="status" className="nq-cf-note">{note}</p>}
    {error && <p role="alert" className="nq-cf-error">{error}</p>}
  </Shell>;
}
