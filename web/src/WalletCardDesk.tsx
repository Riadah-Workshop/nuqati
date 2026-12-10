// "Wallet card" on the Workshop Requests page: the company chooses what its drivers' cards show, and every scan of a card's QR
// code is listed. Words and rules: walletScanUi.ts. The server: backend/app/features/wallet_card_scan.py.
import { useEffect, useState } from 'react';
import { CARD_PARTS, type CardShow, type Scan, canChoose, numberWarning, odometerText, partHelp, partName, readScans, readShow, sameShow, scanTime, serviceText, showBody, showSummary, withPart } from './walletScanUi';
import './company-features.css';

type Lang = 'en' | 'ar';
type Request = (path: string, options?: RequestInit) => Promise<any>;

export default function WalletCardDesk({ companyId, role, lang, request }: { companyId: string; role: string; lang: Lang; request: Request }) {
  const en = lang === 'en';
  const [saved, setSaved] = useState<CardShow | null>(null);
  const [draft, setDraft] = useState<CardShow>(readShow(null));
  const [scans, setScans] = useState<Scan[] | null>(null);
  const [numberSet, setNumberSet] = useState(true);
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState('');
  const [error, setError] = useState('');
  useEffect(() => {
    let alive = true;
    setSaved(null); setScans(null); setNote(''); setError('');
    if (!companyId) return;
    request(`/api/v1/companies/${companyId}/wallet-card`)
      .then(result => { if (!alive) return; const show = readShow(result.show); setSaved(show); setDraft(show); })
      .catch(reason => { if (alive) setError(String(reason)); });
    request(`/api/v1/workshop/wallet-scans?company_id=${companyId}&days=90`)
      .then(result => { if (!alive) return; setScans(readScans(result)); setNumberSet(result.whatsapp_number_set !== false); })
      .catch(reason => { if (alive) setError(String(reason)); });
    return () => { alive = false; };
  }, [companyId]);
  async function save() {
    setBusy(true); setNote(''); setError('');
    try {
      const result = await request(`/api/v1/companies/${companyId}/wallet-card`, { method: 'PUT', body: JSON.stringify(showBody(draft)) });
      const show = readShow(result.show); setSaved(show); setDraft(show);
      setNote(en ? 'Saved. A driver sees the change the next time he adds the card.' : 'حُفظ. يرى السائق التغيير عند إضافة البطاقة مرة أخرى.');
    } catch (reason) { setError(String(reason)); } finally { setBusy(false); }
  }
  if (!companyId) return <p className="nq-cf-note">{en ? 'Choose a company first.' : 'اختر شركة أولاً.'}</p>;
  const may = canChoose(role);
  return <>
    <section className="panel nq-cf" aria-label={en ? 'What the wallet card shows' : 'ما تعرضه بطاقة المحفظة'}>
      <div className="panel-heading"><div><h3>{en ? 'What the wallet card shows' : 'ما تعرضه بطاقة المحفظة'}</h3>
        <p>{en ? 'The driver\'s name and the company are always on the card. Choose the rest.' : 'اسم السائق والشركة دائماً على البطاقة. اختر الباقي.'}{!may && (en ? ' Only the company admin changes this.' : ' يغيّر هذا مدير الشركة فقط.')}</p></div></div>
      {saved === null && !error ? <p>{en ? 'Loading…' : 'جارٍ التحميل…'}</p> : saved !== null && <>
        <div className="nq-cf-list">{CARD_PARTS.map(part => <label key={part} className={'nq-cf-item' + (draft[part] ? ' is-on' : '')}>
          <input type="checkbox" checked={draft[part]} disabled={busy || !may} onChange={e => setDraft(withPart(draft, part, e.target.checked))}/>
          <span><strong>{partName(part, lang)}</strong><small>{partHelp(part, lang)}</small></span>
        </label>)}</div>
        <div className="nq-cf-footer"><span>{showSummary(draft, lang)}</span>
          {may && <button type="button" className="primary" disabled={busy || sameShow(saved, draft)} onClick={save}>{busy ? (en ? 'Saving…' : 'جارٍ الحفظ…') : (en ? 'Save card' : 'حفظ البطاقة')}</button>}</div>
      </>}
      {note && <p role="status" className="nq-cf-note">{note}</p>}
      {error && <p role="alert" className="nq-cf-error">{error}</p>}
    </section>
    <section className="panel nq-cf" aria-label={en ? 'Card scans' : 'مسحات البطاقة'}>
      <div className="panel-heading"><div><h3>{en ? 'Card scans' : 'مسحات البطاقة'}</h3>
        <p>{en ? 'Each time a card\'s QR code is scanned, in the last 90 days. Times are Riyadh time.' : 'كل مرة يُمسح فيها رمز QR لبطاقة خلال آخر 90 يوماً. الأوقات بتوقيت الرياض.'}</p></div></div>
      {!numberSet && <p role="note" className="nq-cf-error">{numberWarning(false, lang)}</p>}
      {scans === null ? (!error && <p>{en ? 'Loading…' : 'جارٍ التحميل…'}</p>) : scans.length === 0 ? <p>{en ? 'No scans yet.' : 'لا مسحات بعد.'}</p> :
        <div className="nq-cf-scans"><table><thead><tr>
          <th>{en ? 'Time' : 'الوقت'}</th><th>{en ? 'Plate' : 'اللوحة'}</th><th>{en ? 'Vehicle' : 'المركبة'}</th><th>{en ? 'Odometer' : 'العداد'}</th><th>{en ? 'Last service' : 'آخر صيانة'}</th><th>WhatsApp</th>
        </tr></thead><tbody>{scans.map(scan => <tr key={scan.id}>
          <td>{scanTime(scan.scanned_at)}</td><td>{scan.plate || '—'}</td><td>{scan.vehicle || '—'}</td><td>{odometerText(scan.odometer_km)}</td><td>{serviceText(scan)}</td>
          <td>{scan.whatsapp ? (en ? 'Opened' : 'فُتح') : (en ? 'Recorded only' : 'سُجّل فقط')}</td>
        </tr>)}</tbody></table></div>}
    </section>
  </>;
}
