import { useEffect, useState, type FormEvent } from 'react';
import { Download, Trash2 } from 'lucide-react';
import { PUBLIC_PATH, contactOk, exportFileName, sourceLabel, statusLabel, whatHappens, type Lang } from './accountDeletionUi';

// Deleting an account and a copy of one's own data (December 2026). Server: backend/app/features/account_lifecycle.py.
//   MyDataAndDeletion      My account: download my data, ask to delete my account (with the password), take the request back
//   DeletionRequests       Users page, Company Admin and Super Admin: complete or decline the requests
//   PublicDeletionPage     /delete-account, no sign-in: the web link Google Play asks for

type Request = (path: string, options?: RequestInit) => Promise<any>;
const texts = (lang: Lang) => (en: string, ar: string) => (lang === 'ar' ? ar : en);
const errorText = (e: unknown) => String(e).replace(/^Error:\s*/, '');

export function MyDataAndDeletion({ lang, api, token, request }: { lang: Lang; api: string; token: string; request: Request }) {
  const t = texts(lang);
  const [open, setOpen] = useState<{ id: number; requested_at: string } | null>(null);
  const [password, setPassword] = useState('');
  const [reason, setReason] = useState('');
  const [sure, setSure] = useState(false);
  const [status, setStatus] = useState('');
  const [busy, setBusy] = useState(false);

  useEffect(() => { request('/api/v1/account/deletion-request').then(d => setOpen(d.request)).catch(() => setOpen(null)); }, []);

  async function download() {
    setStatus('');
    try {
      const r = await fetch(`${api}/api/v1/account/export`, { headers: { Authorization: `Bearer ${token}` } });
      if (!r.ok) { const d = await r.json().catch(() => ({})); throw new Error(d.detail || `HTTP ${r.status}`); }
      const url = URL.createObjectURL(await r.blob());
      const a = document.createElement('a');
      a.href = url; a.download = exportFileName(new Date()); a.click();
      setTimeout(() => URL.revokeObjectURL(url), 5000);
      setStatus(t('Your data was downloaded as a JSON file.', 'تم تنزيل بياناتك في ملف JSON.'));
    } catch (e) { setStatus(errorText(e)); }
  }

  async function ask(e: FormEvent) {
    e.preventDefault(); setStatus('');
    if (!sure) { setStatus(t('Tick the box to confirm.', 'ضع علامة في المربع للتأكيد.')); return; }
    setBusy(true);
    try {
      const d = await request('/api/v1/account/deletion-request', { method: 'POST', body: JSON.stringify({ current_password: password, reason, source: 'web' }) });
      setOpen(d.request); setPassword(''); setReason(''); setSure(false);
      setStatus(t('Request sent. Your company will complete it; we emailed you a confirmation.', 'تم إرسال الطلب. ستُتمه شركتك، وأرسلنا إليك تأكيداً بالبريد.'));
    } catch (e) { setStatus(errorText(e)); } finally { setBusy(false); }
  }

  async function takeBack() {
    setStatus('');
    try { await request('/api/v1/account/deletion-request', { method: 'DELETE' }); setOpen(null); setStatus(t('Request taken back. Your account stays as it is.', 'تم سحب الطلب. يبقى حسابك كما هو.')); }
    catch (e) { setStatus(errorText(e)); }
  }

  return <div className="nuqati-account-grid nq-my-data">
    <div className="nuqati-account-card nq-account-plain">
      <div className="nuqati-account-card-heading"><div><h4>{t('Download your data', 'تنزيل بياناتك')}</h4>
        <p>{t('A copy of what Nuqati keeps about your account: profile, trips of the last year and sign-ins of the last 90 days.', 'نسخة مما يحتفظ به نقاطي عن حسابك: الملف الشخصي ورحلات آخر سنة وعمليات الدخول خلال آخر 90 يوماً.')}</p></div></div>
      <button type="button" className="refresh" onClick={() => void download()}><Download size={15} /> {t('Download my data', 'تنزيل بياناتي')}</button>
    </div>
    {open
      ? <div className="nuqati-account-card nq-account-plain nq-account-danger" role="status">
          <div className="nuqati-account-card-heading"><div><h4>{t('Deletion requested', 'تم طلب حذف الحساب')}</h4>
            <p>{t('Requested on', 'تاريخ الطلب')} {new Date(open.requested_at).toLocaleDateString(lang === 'ar' ? 'ar-SA' : 'en-GB')}. {whatHappens(lang)[0]}</p></div></div>
          <button type="button" className="refresh" onClick={() => void takeBack()}>{t('Take the request back', 'سحب الطلب')}</button>
        </div>
      : <form className="nuqati-account-card nq-account-danger" onSubmit={ask} aria-label={t('Delete your account', 'حذف حسابك')}>
          <div className="nuqati-account-card-heading"><div><h4>{t('Delete your account', 'حذف حسابك')}</h4></div></div>
          <ul className="nq-account-list">{whatHappens(lang).map(line => <li key={line}>{line}</li>)}</ul>
          <label>{t('Reason (optional)', 'السبب (اختياري)')}<input type="text" maxLength={500} value={reason} onChange={e => setReason(e.target.value)} /></label>
          <label>{t('Current password', 'كلمة المرور الحالية')}<input type="password" autoComplete="current-password" required value={password} onChange={e => setPassword(e.target.value)} /></label>
          <label className="nq-keep-signed-in"><input type="checkbox" checked={sure} onChange={e => setSure(e.target.checked)} /><span>{t('I understand that my account will be deleted and cannot be restored.', 'أفهم أن حسابي سيُحذف ولا يمكن استعادته.')}</span></label>
          <button className="refresh danger" type="submit" disabled={busy}><Trash2 size={15} /> {t('Ask to delete my account', 'طلب حذف حسابي')}</button>
        </form>}
    {status && <div className="notice nuqati-account-status" role="status">{status}</div>}
  </div>;
}

type Row = { id: number; user_id: number | null; source: string; status: string; reason: string; note: string; requested_at: string; handled_at: string | null;
  contact: string; full_name: string | null; email: string; role: string | null; company_name: string | null; driver_id: number | null };

export function DeletionRequests({ lang, request, isSuperAdmin, myId }: { lang: Lang; request: Request; isSuperAdmin: boolean; myId: number }) {
  const t = texts(lang);
  const [rows, setRows] = useState<Row[]>([]);
  const [show, setShow] = useState<'pending' | 'all'>('pending');
  const [message, setMessage] = useState('');
  const load = () => request(`/api/v1/account-deletion-requests?status=${show}`).then(setRows).catch(e => setMessage(errorText(e)));
  useEffect(() => { void load(); }, [show]);

  async function complete(row: Row) {
    const who = row.full_name || row.contact || `#${row.id}`;
    const question = row.source === 'public'
      ? t(`Mark the request from ${who} as done?\n\nA request from the public page names no account: first confirm who it is, then deactivate or delete the account in Drivers or Users.`,
        `تعليم طلب ${who} كمنجز؟\n\nالطلب من الصفحة العامة لا يحدد حساباً: تحقّق أولاً من الهوية ثم أوقف الحساب أو احذفه من السائقين أو المستخدمين.`)
      : t(`Delete the account of ${who} now?\n\nFirst check that no dispute or legal hold needs this person's records. Name, email, phone, Iqama / ID and photo are removed, every session ends, and it cannot be undone. Trips stay without the name.`,
        `حذف حساب ${who} الآن؟\n\nتحقّق أولاً من عدم وجود نزاع أو التزام نظامي يتطلب سجلات هذا الشخص. يُزال الاسم والبريد والهاتف والإقامة / الهوية والصورة، وتنتهي كل الجلسات، ولا يمكن التراجع. تبقى الرحلات دون الاسم.`);
    if (!window.confirm(question)) return;
    try { await request(`/api/v1/account-deletion-requests/${row.id}/complete`, { method: 'POST', body: JSON.stringify({ note: '' }) }); setMessage(t('Done.', 'تم.')); void load(); }
    catch (e) { setMessage(errorText(e)); }
  }

  async function decline(row: Row) {
    const note = window.prompt(t('Why is the request declined? The person is told.', 'لماذا رُفض الطلب؟ سيُبلَّغ صاحبه بالسبب.'), '');
    if (note === null) return;
    try { await request(`/api/v1/account-deletion-requests/${row.id}/decline`, { method: 'POST', body: JSON.stringify({ note }) }); setMessage(t('Declined.', 'تم الرفض.')); void load(); }
    catch (e) { setMessage(errorText(e)); }
  }

  if (!rows.length && show === 'pending' && !message) return null;
  return <section className="panel nq-deletion-requests" aria-label={t('Requests to delete an account', 'طلبات حذف الحساب')}>
    <div className="panel-heading"><div><h3>{t('Requests to delete an account', 'طلبات حذف الحساب')}</h3>
      <p>{t('Complete or decline each request within 30 days.', 'أتمّ كل طلب أو ارفضه خلال 30 يوماً.')}</p></div>
      <button type="button" className="refresh" onClick={() => setShow(show === 'pending' ? 'all' : 'pending')}>{show === 'pending' ? t('Show all', 'عرض الكل') : t('Open only', 'المفتوحة فقط')}</button></div>
    <div className="table-wrap"><table><thead><tr>
      <th>{t('Person', 'الشخص')}</th>{isSuperAdmin && <th>{t('Company', 'الشركة')}</th>}<th>{t('From', 'المصدر')}</th><th>{t('Requested', 'تاريخ الطلب')}</th>
      <th>{t('Reason', 'السبب')}</th><th>{t('Status', 'الحالة')}</th><th>{t('Actions', 'الإجراءات')}</th></tr></thead>
      <tbody>{rows.map(row => <tr key={row.id}>
        <td>{row.full_name || <span dir="ltr">{row.contact}</span>}{row.email && <small dir="ltr" style={{ display: 'block' }}>{row.email}</small>}</td>
        {isSuperAdmin && <td>{row.company_name || '—'}</td>}
        <td>{sourceLabel(row.source, lang)}</td>
        <td>{new Date(row.requested_at).toLocaleDateString(lang === 'ar' ? 'ar-SA' : 'en-GB')}</td>
        <td>{row.reason || '—'}{row.note && <small style={{ display: 'block' }}>{row.note}</small>}</td>
        <td>{statusLabel(row.status, lang)}</td>
        <td>{row.status === 'pending' && row.user_id !== myId && <span style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
          <button type="button" className="refresh danger" onClick={() => void complete(row)}>{row.source === 'public' ? t('Mark done', 'تعليم كمنجز') : t('Delete account', 'حذف الحساب')}</button>
          <button type="button" className="refresh" onClick={() => void decline(row)}>{t('Decline', 'رفض')}</button></span>}</td>
      </tr>)}</tbody></table></div>
    {!rows.length && <div className="empty">{t('No requests.', 'لا توجد طلبات.')}</div>}
    {message && <div className="notice" role="status">{message}</div>}
    <small>{t('Your own request is completed by another administrator.', 'طلبك أنت يُتمه مسؤول آخر.')}</small>
  </section>;
}

export function PublicDeletionPage({ lang, api, logo, onLang }: { lang: Lang; api: string; logo: string; onLang: () => void }) {
  const t = texts(lang);
  const [contact, setContact] = useState('');
  const [company, setCompany] = useState('');
  const [message, setMessage] = useState('');
  const [status, setStatus] = useState('');
  const [sent, setSent] = useState(false);

  async function send(e: FormEvent) {
    e.preventDefault(); setStatus('');
    if (!contactOk(contact)) { setStatus(t('Enter the email address or phone number of the account.', 'اكتب البريد الإلكتروني أو رقم الهاتف المرتبط بالحساب.')); return; }
    try {
      const r = await fetch(`${api}/api/v1/public/account-deletion-request`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ contact, company, message }) });
      const d = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(d.detail || `HTTP ${r.status}`);
      setSent(true);
    } catch (e) { setStatus(errorText(e)); }
  }

  return <div className="login-screen"><form className="login-card" onSubmit={send}>
    <img src={logo} alt="Nuqati" />
    <h2>{t('Delete a Nuqati account', 'حذف حساب في نقاطي')}</h2>
    <p>{t('If you can still sign in, the quickest way is in the app (Settings, Delete my account) or in the dashboard (My account).', 'إذا كنت تستطيع تسجيل الدخول، فالأسرع من التطبيق (الإعدادات، حذف حسابي) أو من لوحة التحكم (حسابي).')}</p>
    <ul className="nq-account-list">{whatHappens(lang).slice(0, 3).map(line => <li key={line}>{line}</li>)}</ul>
    {sent
      ? <div className="notice" role="status">{t('Received. If the details match an account, the workshop will contact you to confirm who you are and complete the deletion within 30 days.', 'تم الاستلام. إذا طابقت البيانات حساباً، ستتواصل معك الورشة للتحقق من هويتك وإتمام الحذف خلال 30 يوماً.')}</div>
      : <>
          <label>{t('Email or phone number of the account', 'البريد الإلكتروني أو رقم الهاتف المرتبط بالحساب')}<input type="text" dir="ltr" autoComplete="email" required maxLength={255} value={contact} onChange={e => setContact(e.target.value)} /></label>
          <label>{t('Company (optional)', 'الشركة (اختياري)')}<input type="text" autoComplete="organization" maxLength={160} value={company} onChange={e => setCompany(e.target.value)} /></label>
          <label>{t('Anything we should know (optional)', 'ملاحظات (اختياري)')}<input type="text" maxLength={500} value={message} onChange={e => setMessage(e.target.value)} /></label>
          {status && <div className="notice" role="status">{status}</div>}
          <button className="primary" type="submit">{t('Send request', 'إرسال الطلب')}</button>
        </>}
    <button type="button" className="refresh" onClick={onLang}>{lang === 'en' ? 'العربية' : 'English'}</button>
    <a href="/">{t('Back to sign in', 'العودة لتسجيل الدخول')}</a>
  </form></div>;
}

export const isPublicDeletionPath = (pathname: string) => pathname.replace(/\/+$/, '') === PUBLIC_PATH;
