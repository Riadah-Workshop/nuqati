import { useState } from 'react';
import { Download } from 'lucide-react';
import { exportFileName } from './myDataUi';

// A copy of one's own data in My account, "Download my data" (December 2026). Server: backend/app/features/account_export.py.
// Accounts are created and managed by the company, so My account offers no self-service deletion.

type Lang = 'en' | 'ar';
const texts = (lang: Lang) => (en: string, ar: string) => (lang === 'ar' ? ar : en);
const errorText = (e: unknown) => String(e).replace(/^Error:\s*/, '');

export function MyData({ lang, api, token }: { lang: Lang; api: string; token: string }) {
  const t = texts(lang);
  const [status, setStatus] = useState('');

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

  return <div className="nuqati-account-grid nq-my-data">
    <div className="nuqati-account-card nq-account-plain">
      <div className="nuqati-account-card-heading"><div><h4>{t('Download your data', 'تنزيل بياناتك')}</h4>
        <p>{t('A copy of what Nuqati keeps about your account: profile, trips of the last year and sign-ins of the last 90 days.', 'نسخة مما يحتفظ به نقاطي عن حسابك: الملف الشخصي ورحلات آخر سنة وعمليات الدخول خلال آخر 90 يوماً.')}</p></div></div>
      <button type="button" className="refresh" onClick={() => void download()}><Download size={15} /> {t('Download my data', 'تنزيل بياناتي')}</button>
    </div>
    {status && <div className="notice nuqati-account-status" role="status">{status}</div>}
  </div>;
}
