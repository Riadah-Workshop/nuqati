// Overview, December 2026: the band at the top of the page (the platform's promise next to the fleet's live motion), and the
// Vehicle use card (which vehicles work, which stand idle 7+ days, the busiest three). The live numbers come from
// /api/v1/fleet/overview/motion (read every 30 s by App.tsx); vehicle use from /api/v1/fleet/overview/vehicle-use.
// Motion is kept to what carries meaning: the car on the road, the live dot, numbers that count to their new value.
import { useEffect, useRef, useState } from 'react';
import { STATUS_COLOUR, VEHICLE_STATUSES, statusName } from './vehicleStatusUi';
import './vehicle-status.css';
import { CarFront, Gauge, Route, ShieldCheck, Wrench } from 'lucide-react';
import './overview-hero.css';

type Lang = 'en' | 'ar';
type Motion = { moving?: number; stationary?: number; unknown?: number; as_of?: string } | undefined;

// counts from the old value to the new one, so a change in the fleet is seen
function useCount(target: number) {
  const [shown, setShown] = useState(target);
  const from = useRef(target);
  useEffect(() => {
    const reduce = typeof window !== 'undefined' && window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    if (reduce) { setShown(target); from.current = target; return; }
    const start = performance.now(), a = from.current;
    let frame = 0;
    const step = (t: number) => {
      const k = Math.min(1, (t - start) / 900);
      setShown(Math.round(a + (target - a) * (1 - Math.pow(1 - k, 3))));
      if (k < 1) frame = requestAnimationFrame(step); else from.current = target;
    };
    frame = requestAnimationFrame(step);
    return () => cancelAnimationFrame(frame);
  }, [target]);
  return shown;
}

function Tile({ kind, label, value, pct, onOpen }: { kind: 'moving' | 'stationary' | 'offline'; label: string; value: number; pct: number; onOpen?: () => void }) {
  const n = useCount(value);
  return <button type="button" className={`nq-hero-tile is-${kind}`} onClick={onOpen} disabled={!onOpen}>
    <span className="nq-hero-tile-label"><i aria-hidden="true" />{label}</span>
    <strong>{n}</strong>
    <small>{pct}%</small>
  </button>;
}

export function OverviewHero({ lang, motion, error, onOpenLive }: { lang: Lang; motion: Motion; error?: string; onOpenLive?: () => void }) {
  const en = lang === 'en';
  const moving = Math.max(0, Number(motion?.moving || 0)), stationary = Math.max(0, Number(motion?.stationary || 0)), offline = Math.max(0, Number(motion?.unknown || 0));
  const total = moving + stationary + offline;
  const pct = (v: number) => total ? Math.round(100 * v / total) : 0;
  const shownTotal = useCount(total);
  const r = 54, c = 2 * Math.PI * r;
  const seg = (v: number) => total ? c * v / total : 0;
  const updated = motion?.as_of ? new Date(motion.as_of).toLocaleTimeString(en ? 'en-GB' : 'ar-SA-u-nu-latn', { timeZone: 'Asia/Riyadh', hour: '2-digit', minute: '2-digit', second: '2-digit' }) : '';
  const tags = [[<Gauge size={15} key="g" />, en ? 'Driver Scores' : 'نقاط السائقين'], [<Route size={15} key="r" />, en ? 'Motion Monitoring' : 'مراقبة الحركة'],
    [<ShieldCheck size={15} key="s" />, en ? 'Safety Insights' : 'مؤشرات السلامة'], [<Wrench size={15} key="w" />, en ? 'Fleet Maintenance' : 'صيانة الأسطول']] as const;
  return <section className="nq-hero" dir={en ? 'ltr' : 'rtl'} aria-label={en ? 'Nuqati and the fleet right now' : 'نقاطي والأسطول الآن'}>
    <div className="nq-hero-copy">
      <span className="nq-hero-eyebrow">{en ? 'Nuqati · Driver performance platform' : 'نقاطي · منصة أداء السائقين'}</span>
      <h2>{en ? 'Smarter Driving. Safer Behavior. Better Fleet Performance.' : 'قيادة أذكى. سلوك أكثر أماناً. أداء أفضل للأسطول.'}</h2>
      <p>{en ? 'Track driver motion, safety points, fleet activity and maintenance insights in one place.' : 'تابع حركة السائقين ونقاط السلامة ونشاط الأسطول ومؤشرات الصيانة في مكان واحد.'}</p>
      <div className="nq-hero-tags">{tags.map(([icon, text]) => <span key={String(text)}>{icon}{text}</span>)}</div>
      <div className="nq-hero-road" aria-hidden="true">
        <svg viewBox="0 0 600 60" preserveAspectRatio="none"><path id="nq-hero-path" d="M0 44 C 120 44, 160 14, 300 22 S 480 50, 600 18" /><path className="nq-hero-dash" d="M0 44 C 120 44, 160 14, 300 22 S 480 50, 600 18" /></svg>
        <div className="nq-hero-mover"><CarFront size={22} /></div>
      </div>
      <span className="nq-hero-brand">{en ? 'By Al-Riadah Workshop' : 'من ورشة حلول الريادة'}</span>
    </div>
    <div className="nq-hero-live">
      <div className="nq-hero-live-head"><span className="nq-hero-pulse" aria-hidden="true" /><b>{en ? 'Live vehicle motion' : 'حركة المركبات الآن'}</b>
        {updated && <small>{en ? `updated ${updated}` : `آخر تحديث ${updated}`}</small>}</div>
      {error ? <p role="alert" className="notice">{en ? 'Live motion unavailable: check connectivity and refresh.' : 'حالة الحركة المباشرة غير متاحة: تحقق من الاتصال وأعد التحديث.'}</p> : <>
        <div className="nq-hero-live-body">
          <svg className="nq-hero-ring" viewBox="0 0 140 140" role="img" aria-label={en ? `Moving ${moving}, stationary ${stationary}, offline ${offline}` : `متحركة ${moving}، متوقفة ${stationary}، غير متصلة ${offline}`}>
            <circle cx="70" cy="70" r={r} className="nq-ring-bg" />
            <circle cx="70" cy="70" r={r} className="nq-ring-moving" strokeDasharray={`${seg(moving)} ${c}`} />
            <circle cx="70" cy="70" r={r} className="nq-ring-stationary" strokeDasharray={`${seg(stationary)} ${c}`} strokeDashoffset={-seg(moving)} />
            <circle cx="70" cy="70" r={r} className="nq-ring-offline" strokeDasharray={`${seg(offline)} ${c}`} strokeDashoffset={-(seg(moving) + seg(stationary))} />
            <text x="70" y="70" className="nq-ring-total">{shownTotal}</text>
            <text x="70" y="90" className="nq-ring-caption">{en ? 'vehicles' : 'مركبة'}</text>
          </svg>
          <div className="nq-hero-tiles">
            <Tile kind="moving" label={en ? 'Moving' : 'متحركة'} value={moving} pct={pct(moving)} onOpen={onOpenLive} />
            <Tile kind="stationary" label={en ? 'Stationary' : 'متوقفة'} value={stationary} pct={pct(stationary)} onOpen={onOpenLive} />
            <Tile kind="offline" label={en ? 'Unknown / offline' : 'غير معروفة / غير متصلة'} value={offline} pct={pct(offline)} onOpen={onOpenLive} />
          </div>
        </div>
        <p className="nq-hero-note">{en ? 'Moving ≥ 5 km/h, stationary ≤ 2 km/h, from GPS of the last 5 minutes. Refreshes every 30 s.' : 'متحركة ≥ 5 كم/س، متوقفة ≤ 2 كم/س، من GPS آخر 5 دقائق. يتحدث كل 30 ثانية.'}</p>
      </>}
    </div>
  </section>;
}

export type VehicleUse = {
  idle_days: number; vehicle_count: number; used: number; idle_count: number; used_pct: number;
  idle: { vehicle_id: number; plate: string; make_model: string; driver: string | null; last_trip_at: string | null; days_idle: number | null }[];
  busiest: { vehicle_id: number; plate: string; driver: string | null; km: number; trips: number }[];
  by_status?: Record<string, number>;   // December 2026: vehicles by status; Parked, In workshop, Accident and Inactive are not listed as idle
};

export function VehicleUseCard({ lang, companyId, load, onOpenVehicle, onOpenBoard }: {
  lang: Lang; companyId: string; load: (path: string) => Promise<any>;
  onOpenVehicle: (id: number) => void; onOpenBoard?: () => void;
}) {
  const en = lang === 'en';
  const [data, setData] = useState<VehicleUse | null>(null);
  const [err, setErr] = useState('');
  useEffect(() => {
    let live = true;
    const read = async () => {
      try { const q = companyId ? `?company_id=${encodeURIComponent(companyId)}` : ''; const d = await load(`/api/v1/fleet/overview/vehicle-use${q}`); if (live) { setData(d); setErr(''); } }
      catch (e) { if (live) setErr(String(e)); }
    };
    void read();
    const timer = window.setInterval(() => void read(), 300000);
    return () => { live = false; window.clearInterval(timer); };
  }, [companyId]);
  const idleText = (d: number | null) => d === null ? (en ? 'never used' : 'لم تُستخدم') : (en ? `no trip for ${d} days` : `بلا رحلة منذ ${d} يوم`);
  return <article className="nq-use" dir={en ? 'ltr' : 'rtl'}>
    <header><h3>{en ? 'Vehicle use' : 'استخدام المركبات'}</h3><small>{en ? 'last 7 days' : 'آخر 7 أيام'}</small></header>
    {err && <p className="notice">{en ? 'Vehicle use is unavailable right now.' : 'استخدام المركبات غير متاح الآن.'}</p>}
    {data && <>
      <div className="nq-use-head"><strong>{data.used}</strong><span>{en ? `of ${data.vehicle_count} vehicles drove (${data.used_pct}%)` : `من ${data.vehicle_count} مركبة قادت (${data.used_pct}%)`}</span></div>
      <div className="nq-use-bar" role="img" aria-label={`${data.used_pct}%`}><i style={{ width: `${data.used_pct}%` }} /></div>
      {data.by_status && VEHICLE_STATUSES.some(s => s !== 'active' && (data.by_status?.[s] || 0) > 0) && <div className="nq-use-status" role="list" aria-label={en ? 'Vehicles by status' : 'المركبات حسب الحالة'}>
        {VEHICLE_STATUSES.filter(s => (data.by_status?.[s] || 0) > 0).map(s => <span key={s} role="listitem" className="nq-vstatus" style={{ ['--c' as any]: STATUS_COLOUR[s] }}>{data.by_status?.[s]} {statusName(s, lang)}</span>)}
      </div>}
      <div className="nq-use-cols">
        <section>
          <h4>{en ? `Idle ${data.idle_days}+ days` : `متوقفة ${data.idle_days}+ أيام`} <b>{data.idle_count}</b></h4>
          {!data.idle.length ? <p className="nq-use-empty">{en ? 'Every vehicle drove this week.' : 'كل المركبات قادت هذا الأسبوع.'}</p> :
            <ul>{data.idle.map(v => <li key={v.vehicle_id}>
              <div><b>{v.plate}</b><small>{[v.make_model, v.driver || (en ? 'no driver' : 'بلا سائق')].filter(Boolean).join(' · ')}</small></div>
              <span className={`nq-use-days ${v.days_idle === null || v.days_idle >= 14 ? 'is-long' : ''}`}>{idleText(v.days_idle)}</span>
              <button type="button" className="refresh" onClick={() => onOpenVehicle(v.vehicle_id)}>{en ? 'Open' : 'فتح'}</button>
            </li>)}</ul>}
          {data.idle_count > data.idle.length && <small className="nq-use-more">{en ? `and ${data.idle_count - data.idle.length} more` : `و${data.idle_count - data.idle.length} أخرى`}</small>}
          {onOpenBoard && data.idle_count > 0 && <button type="button" className="nq-use-link" onClick={onOpenBoard}>{en ? 'Reassign on the Assignment Board' : 'إعادة الإسناد من لوحة الربط'}</button>}
        </section>
        <section>
          <h4>{en ? 'Busiest vehicles' : 'الأكثر استخداماً'}</h4>
          {!data.busiest.length ? <p className="nq-use-empty">{en ? 'No trips in the last 7 days.' : 'لا رحلات في آخر 7 أيام.'}</p> :
            <ol>{data.busiest.map(v => <li key={v.vehicle_id}><button type="button" onClick={() => onOpenVehicle(v.vehicle_id)}><b>{v.plate}</b><small>{v.driver || ''}</small></button><span>{Math.round(v.km).toLocaleString()} km · {v.trips} {en ? 'trips' : 'رحلات'}</span></li>)}</ol>}
          <p className="nq-use-why">{en ? 'Idle vehicles can be reassigned, rented out or returned; the busiest reach their next service sooner.' : 'المركبات المتوقفة يمكن إعادة إسنادها أو تأجيرها أو إرجاعها؛ والأكثر استخداماً تصل لصيانتها التالية أسرع.'}</p>
        </section>
      </div>
    </>}
  </article>;
}
