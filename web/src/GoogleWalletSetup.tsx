// Google Wallet card setup (Android) for the Super Admin: the Issuer ID and the service account's key file, once.
// Words and rules: googleWalletUi.ts. The server keeps the key sealed and never sends it back (features/google_wallet.py).
import { useEffect, useState } from 'react';
import { GOOGLE_STEPS, GOOGLE_WALLET_CONSOLE_URL, type GoogleWalletStatus, googleFormProblem, googleSetupBody, googleStatusLine, readGoogleStatus } from './googleWalletUi';
import './company-features.css';

type Lang = 'en' | 'ar';
type Request = (path: string, options?: RequestInit) => Promise<any>;
const PATH = '/api/v1/admin/wallet-card/google';

export default function GoogleWalletSetup({ lang, request, page = false, onStatus }: { lang: Lang; request: Request; page?: boolean; onStatus?: (status: GoogleWalletStatus) => void }) {
  const en = lang === 'en';
  const [status, setStatus] = useState<GoogleWalletStatus | null>(null);
  const [issuerId, setIssuerId] = useState('');
  const [keyFile, setKeyFile] = useState('');
  const [fileName, setFileName] = useState('');
  const [busy, setBusy] = useState(false);
  useEffect(() => { if (status) onStatus?.(status); }, [status]);
  const [note, setNote] = useState('');
  const [error, setError] = useState('');
  useEffect(() => { request(PATH).then(r => setStatus(readGoogleStatus(r))).catch(reason => setError(String(reason))); }, []);
  async function choose(file: File | null) {
    setError(''); setKeyFile(''); setFileName('');
    if (!file) return;
    try { setKeyFile(await file.text()); setFileName(file.name); } catch { setError(en ? 'The file could not be read.' : 'تعذّرت قراءة الملف.'); }
  }
  async function save() {
    const problem = googleFormProblem(issuerId, keyFile, lang);
    if (problem) { setError(problem); return; }
    setBusy(true); setNote(''); setError('');
    try {
      setStatus(readGoogleStatus(await request(PATH, { method: 'PUT', body: JSON.stringify(googleSetupBody(issuerId, keyFile)) })));
      setKeyFile(''); setFileName(''); setIssuerId('');
      setNote(en ? 'The Google Wallet card is on. Drivers on Android now see "My card in Google Wallet" in Settings.' : 'بطاقة محفظة Google مفعّلة. يرى سائقو أندرويد الآن «بطاقتي في محفظة Google» في الإعدادات.');
    } catch (reason) { setError(String(reason)); } finally { setBusy(false); }
  }
  async function forget() {
    if (!window.confirm(en ? 'Switch the Google Wallet card off and forget the key? Cards already saved stay, but no new ones are made.' : 'إيقاف بطاقة محفظة Google ونسيان المفتاح؟ تبقى البطاقات المحفوظة لكن لا تُصدر بطاقات جديدة.')) return;
    setBusy(true); setNote(''); setError('');
    try { setStatus(readGoogleStatus(await request(PATH, { method: 'DELETE' }))); } catch (reason) { setError(String(reason)); } finally { setBusy(false); }
  }
  const Shell = page ? 'section' : 'details';
  return <Shell className={'panel nq-cf nq-wc' + (page ? ' is-page' : '')}>{page ? <header className="nq-wc-head"><strong>{en ? 'Google Wallet card (Android)' : 'بطاقة محفظة Google (أندرويد)'}</strong>{status && <span> · {googleStatusLine(status, lang)}</span>}</header> : <summary><strong>{en ? 'Google Wallet card (Android)' : 'بطاقة محفظة Google (أندرويد)'}</strong>{status && <span> · {googleStatusLine(status, lang)}</span>}</summary>}
    {status?.problem && <p role="alert" className="nq-cf-error">{status.problem}</p>}
    {status && !status.logo && <p role="note" className="nq-cf-error">{en ? 'The server has no public address set (NUQATI_PUBLIC_ORIGIN), so the card has no logo and its QR code is a plain code.' : 'لا يوجد عنوان عام للخادم (NUQATI_PUBLIC_ORIGIN)، لذا البطاقة بلا شعار ورمز QR نصّي فقط.'}</p>}
    {status && <>
      <ol className="nq-wc-steps">{GOOGLE_STEPS[lang].map((text, index) => <li key={index}>{text}{index === 0 && <> <a href={GOOGLE_WALLET_CONSOLE_URL} target="_blank" rel="noreferrer">{en ? 'Open the console' : 'افتح اللوحة'}</a></>}</li>)}</ol>
      {status.setup && <p className="nq-wc-hint">{en ? 'Service account: ' : 'حساب الخدمة: '}<span dir="ltr">{status.setup.client_email}</span></p>}
      <div className="nq-wc-actions">
        <label>{en ? 'Issuer ID' : 'رقم المُصدر'}<input type="text" inputMode="numeric" dir="ltr" value={issuerId} disabled={busy} placeholder="3388000000012345678" onChange={e => { setIssuerId(e.target.value); setError(''); }}/></label>
        <label>{en ? 'Service account key (.json)' : 'مفتاح حساب الخدمة (‎.json)'}<input type="file" accept=".json,application/json" disabled={busy} onChange={e => void choose(e.target.files?.[0] || null)}/></label>
        <button type="button" className="primary" disabled={busy || !keyFile} onClick={save}>{busy ? (en ? 'Working…' : 'جارٍ العمل…') : (status.setup ? (en ? 'Replace setup' : 'استبدال الإعداد') : (en ? 'Save setup' : 'حفظ الإعداد'))}</button>
        {status.setup && <button type="button" disabled={busy} onClick={forget}>{en ? 'Switch off and forget' : 'إيقاف ونسيان'}</button>}
      </div>
      {fileName && <p className="nq-wc-hint">{en ? 'Chosen: ' : 'تم اختيار: '}<span dir="ltr">{fileName}</span></p>}
      <p className="nq-wc-hint">{en ? 'The key file is a secret: it is kept sealed on the server and never shown again. Do not send it by chat or email. The card\'s content, the company switches and the QR code are the same as the Apple card.' : 'ملف المفتاح سرّي: يُحفظ مختوماً على الخادم ولا يُعرض مرة أخرى. لا ترسله عبر المحادثة أو البريد. محتوى البطاقة ومفاتيح الشركة ورمز QR هي نفسها في بطاقة Apple.'}</p>
    </>}
    {note && <p role="status" className="nq-cf-note">{note}</p>}
    {error && <p role="alert" className="nq-cf-error">{error}</p>}
  </Shell>;
}
