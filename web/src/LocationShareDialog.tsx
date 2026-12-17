// Live Tracking, "Share location" (the owner, 17 December 2026): a manager makes a link that shows one vehicle's live location to
// anyone who has it, sends it, sees how often it was opened and stops it. The link is shown once, when it is made.
import { useEffect, useState } from 'react';
import { X } from 'lucide-react';
import { createBody, DURATIONS, shareMessage, stateText, untilText, whatsappUrl, type Lang, type ShareRow } from './locationShareUi';

type Props = { lang: Lang; vehicleId: number; plate: string; tripActive: boolean;
  call: (path: string, options?: RequestInit) => Promise<any>; onClose: () => void };

export default function LocationShareDialog({ lang, vehicleId, plate, tripActive, call, onClose }: Props) {
  const en = lang === 'en';
  const [duration, setDuration] = useState('4');
  const [showDriver, setShowDriver] = useState(false);
  const [showSpeed, setShowSpeed] = useState(false);
  const [note, setNote] = useState('');
  const [made, setMade] = useState<ShareRow | null>(null);
  const [rows, setRows] = useState<ShareRow[]>([]);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [copied, setCopied] = useState(false);

  async function refresh() {
    try { setRows((await call(`/api/v1/fleet/location-shares?vehicle_id=${vehicleId}`)).shares || []); } catch (e) { setError(String((e as Error).message || e)); }
  }
  useEffect(() => { void refresh(); }, [vehicleId]);

  async function create() {
    setBusy(true); setError('');
    try {
      const row = await call('/api/v1/fleet/location-shares', { method: 'POST', body: JSON.stringify(createBody(duration, showDriver, showSpeed, note, vehicleId)) });
      setMade(row); setNote(''); await refresh();
    } catch (e) { setError(String((e as Error).message || e)); }
    finally { setBusy(false); }
  }
  async function stop(id: number) {
    if (!window.confirm(en ? 'Stop this link? Whoever has it will no longer see the vehicle.' : 'إيقاف هذا الرابط؟ من لديه لن يرى المركبة بعد الآن.')) return;
    try { await call(`/api/v1/fleet/location-shares/${id}/stop`, { method: 'POST' }); if (made?.id === id) setMade(null); await refresh(); }
    catch (e) { setError(String((e as Error).message || e)); }
  }

  const url = made?.path ? `${window.location.origin}${made.path}` : '';
  const message = made ? shareMessage(url, plate, untilText(made.expires_at, lang), lang) : '';

  return <div className="nq-ls-back" role="dialog" aria-modal="true" aria-label={en ? 'Share location' : 'مشاركة الموقع'} onClick={e => { if (e.target === e.currentTarget) onClose(); }}>
    <div className="nq-ls">
      <header><b>{en ? `Share location · ${plate}` : `مشاركة الموقع · ${plate}`}</b><button type="button" aria-label={en ? 'Close' : 'إغلاق'} onClick={onClose}><X size={16}/></button></header>
      {made ? <section className="nq-ls-made">
        <p>{en ? 'Send this link. Anyone who has it sees the vehicle until it ends; it is shown only now.' : 'أرسل هذا الرابط. من لديه يرى المركبة حتى ينتهي، ولن يظهر مرة أخرى.'}</p>
        <input readOnly value={url} onFocus={e => e.currentTarget.select()} aria-label={en ? 'Link' : 'الرابط'}/>
        <div className="nq-ls-row">
          <button type="button" className="is-main" onClick={() => { void navigator.clipboard?.writeText(url).then(() => { setCopied(true); window.setTimeout(() => setCopied(false), 2000); }); }}>{copied ? (en ? 'Copied' : 'تم النسخ') : (en ? 'Copy link' : 'نسخ الرابط')}</button>
          <a href={whatsappUrl(message)} target="_blank" rel="noopener noreferrer">WhatsApp</a>
          <button type="button" onClick={() => setMade(null)}>{en ? 'Done' : 'تم'}</button>
        </div>
      </section> : <section className="nq-ls-form">
        <fieldset><legend>{en ? 'For how long' : 'المدة'}</legend>
          {DURATIONS.map(d => <label key={d.key} className={d.key === 'trip' && !tripActive ? 'is-off' : ''}>
            <input type="radio" name="nq-ls-duration" value={d.key} checked={duration === d.key} disabled={d.key === 'trip' && !tripActive} onChange={() => setDuration(d.key)}/>{en ? d.en : d.ar}</label>)}
        </fieldset>
        <label className="nq-ls-check"><input type="checkbox" checked={showDriver} onChange={e => setShowDriver(e.target.checked)}/>{en ? "Show the driver's name" : 'إظهار اسم السائق'}</label>
        <label className="nq-ls-check"><input type="checkbox" checked={showSpeed} onChange={e => setShowSpeed(e.target.checked)}/>{en ? 'Show the speed' : 'إظهار السرعة'}</label>
        <label className="nq-ls-note">{en ? 'Sent to (optional)' : 'مرسل إلى (اختياري)'}<input maxLength={120} value={note} onChange={e => setNote(e.target.value)} placeholder={en ? 'e.g. Customer, Al-Nahdi' : 'مثال: العميل، النهدي'}/></label>
        <p className="nq-ls-small">{en ? 'Nothing is shown while the driver has privacy mode on. The driver sees in the app that the vehicle is shared.' : 'لا يظهر شيء إذا فعّل السائق وضع الخصوصية. ويرى السائق في التطبيق أن المركبة مُشاركة.'}</p>
        <button type="button" className="is-main" disabled={busy} onClick={() => void create()}>{busy ? (en ? 'Making the link…' : 'جاري إنشاء الرابط…') : (en ? 'Make the link' : 'إنشاء الرابط')}</button>
      </section>}
      {error && <p className="nq-ls-error" role="alert">{error}</p>}
      <section className="nq-ls-list">
        <h3>{en ? 'Links of this vehicle (30 days)' : 'روابط هذه المركبة (30 يوماً)'}</h3>
        {rows.length === 0 ? <p className="nq-ls-small">{en ? 'None yet.' : 'لا يوجد بعد.'}</p> : <ul>{rows.map(r => <li key={r.id}>
          <span className={`nq-ls-state is-${r.state}`}>{stateText(r.state, lang)}</span>
          <span>{r.note || (en ? 'Link' : 'رابط')} · {r.until_trip_end ? (en ? 'until the trip ends' : 'حتى نهاية الرحلة') : `${en ? 'until' : 'حتى'} ${untilText(r.expires_at, lang)}`}</span>
          <span>{en ? `opened ${r.opens}×` : `فُتح ${r.opens} مرة`}{r.created_by ? ` · ${r.created_by}` : ''}</span>
          {r.state === 'live' && <button type="button" onClick={() => void stop(r.id)}>{en ? 'Stop' : 'إيقاف'}</button>}
        </li>)}</ul>}
      </section>
    </div>
  </div>;
}
