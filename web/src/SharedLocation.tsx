// The page of a shared location link, /share/<secret> (the owner, 17 December 2026). Anyone with the link sees the vehicle on a map,
// without an account. "Show my location" puts the visitor on the same map with the distance: that position stays in this browser and is
// never sent to Nuqati. The buttons open the vehicle's place in Google Maps, Apple Maps or any map app on the phone (Hudhud included).
import { useEffect, useMemo, useRef, useState } from 'react';
import { leafletScriptTag, leafletStyleTag } from './leafletInline';
import { ageText, coordinatesText, distanceM, distanceText, mapAppLinks, motionText, platformOf, untilText, type Lang, type SharedView } from './locationShareUi';
import './shared-location.css';

const API = import.meta.env.VITE_API_BASE_URL ?? '';
const MAPTILER = import.meta.env.VITE_MAPTILER_API_KEY || '';

function mapHtml(key: string): string {
  const tiles = key
    ? `L.tileLayer('https://api.maptiler.com/maps/streets-v4/256/{z}/{x}/{y}.png?key='+encodeURIComponent(${JSON.stringify(key)}),{maxZoom:19,attribution:'&copy; MapTiler &copy; OpenStreetMap'}).addTo(map);`
    : `L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png',{maxZoom:19,attribution:'&copy; OpenStreetMap'}).addTo(map);`;
  return `<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">${leafletStyleTag}<style>html,body,#map{margin:0;height:100%;width:100%}.nq-car{background:#a5d84c;border:3px solid #10283d;border-radius:50%;box-shadow:0 2px 8px #0006}.nq-car.stale{background:#9ca3af}.nq-me{background:#2563eb;border:3px solid #fff;border-radius:50%;box-shadow:0 0 0 6px #2563eb33}.leaflet-tooltip.nq-plate{font:700 12px Arial;padding:2px 6px}</style></head><body><div id="map"></div>${leafletScriptTag}<script>
var map=L.map('map',{zoomControl:true}).setView([24.7136,46.6753],11);${tiles}
var car=null,me=null,meRing=null,fitted=false,first=true;
function icon(cls,size){return L.divIcon({className:cls,iconSize:[size,size],iconAnchor:[size/2,size/2]})}
function apply(d){
 if(d.vehicle){var p=[d.vehicle.lat,d.vehicle.lng];
  if(!car){car=L.marker(p,{icon:icon('nq-car'+(d.vehicle.stale?' stale':''),22),keyboard:false}).addTo(map).bindTooltip(String(d.vehicle.plate),{permanent:true,direction:'top',offset:[0,-12],className:'nq-plate'})}
  else{car.setLatLng(p);car.setIcon(icon('nq-car'+(d.vehicle.stale?' stale':''),22))}
  if(first){map.setView(p,15);first=false}}
 if(d.me){var q=[d.me.lat,d.me.lng];
  if(!me){me=L.marker(q,{icon:icon('nq-me',16),keyboard:false}).addTo(map);meRing=L.circle(q,{radius:d.me.acc||0,color:'#2563eb',weight:1,fillOpacity:.08}).addTo(map)}
  else{me.setLatLng(q);meRing.setLatLng(q);meRing.setRadius(d.me.acc||0)}
  if(!fitted&&car){map.fitBounds(L.latLngBounds([car.getLatLng(),q]).pad(.25));fitted=true}}
 if(d.center==='vehicle'&&car)map.setView(car.getLatLng(),Math.max(map.getZoom(),15));
 if(d.center==='both'&&car&&me)map.fitBounds(L.latLngBounds([car.getLatLng(),me.getLatLng()]).pad(.25));
}
window.addEventListener('message',function(e){if(e.source!==parent)return;var d=e.data;if(d&&d.type==='nq-share')apply(d)});
try{parent.postMessage({type:'nq-share-ready'},'*')}catch(e){}
</script></body></html>`;
}

type Me = { latitude: number; longitude: number; accuracy: number };

export default function SharedLocation({ secret }: { secret: string }) {
  const [lang, setLang] = useState<Lang>(() => (navigator.language || '').toLowerCase().startsWith('ar') ? 'ar' : 'en');
  const en = lang === 'en';
  const [view, setView] = useState<SharedView | null>(null);
  const [problem, setProblem] = useState('');
  const [me, setMe] = useState<Me | null>(null);
  const [meProblem, setMeProblem] = useState('');
  const [copied, setCopied] = useState(false);
  const frame = useRef<HTMLIFrameElement | null>(null);
  const ready = useRef(false);
  const watch = useRef<number | null>(null);
  const html = useMemo(() => mapHtml(MAPTILER), []);
  const platform = platformOf(navigator.userAgent || '');

  useEffect(() => { document.documentElement.lang = lang; document.documentElement.dir = en ? 'ltr' : 'rtl'; document.title = en ? 'Live location · Nuqati' : 'الموقع المباشر · نقاطي'; }, [lang, en]);

  useEffect(() => {
    let stop = false, timer = 0, firstAsk = true;
    async function load() {
      try {
        const r = await fetch(`${API}/api/v1/public/location-shares/${encodeURIComponent(secret)}${firstAsk ? '?first=1' : ''}`);
        firstAsk = false;
        const body = await r.json().catch(() => ({}));
        if (stop) return;
        if (!r.ok) { setProblem(typeof body.detail === 'string' ? body.detail : 'This link is not available.'); if (r.status === 404 || r.status === 410) return; }
        else { setView(body as SharedView); setProblem(''); }
        timer = window.setTimeout(load, ((body as SharedView).poll_seconds || 15) * 1000);
      } catch { if (!stop) { setProblem(en ? 'No connection. Trying again…' : 'لا يوجد اتصال. نحاول مرة أخرى…'); timer = window.setTimeout(load, 15000); } }
    }
    void load();
    return () => { stop = true; window.clearTimeout(timer); };
  }, [secret]);

  function send(extra: Record<string, unknown> = {}) {
    if (!ready.current || !frame.current?.contentWindow) return;
    const p = view?.position;
    frame.current.contentWindow.postMessage({ type: 'nq-share', vehicle: p ? { lat: p.latitude, lng: p.longitude, plate: view!.plate, stale: view!.motion === 'stale' } : null,
      me: me ? { lat: me.latitude, lng: me.longitude, acc: me.accuracy } : null, ...extra }, '*');
  }
  useEffect(() => {
    const onMessage = (e: MessageEvent) => { if (e.source === frame.current?.contentWindow && e.data?.type === 'nq-share-ready') { ready.current = true; send(); } };
    window.addEventListener('message', onMessage);
    return () => window.removeEventListener('message', onMessage);
  });
  useEffect(() => { send(); }, [view, me]);
  useEffect(() => () => { if (watch.current !== null) navigator.geolocation?.clearWatch(watch.current); }, []);

  function showMe() {
    setMeProblem('');
    if (!navigator.geolocation) { setMeProblem(en ? 'This browser cannot give your location.' : 'هذا المتصفح لا يستطيع تحديد موقعك.'); return; }
    if (watch.current !== null) { send({ center: 'both' }); return; }
    watch.current = navigator.geolocation.watchPosition(
      pos => setMe({ latitude: pos.coords.latitude, longitude: pos.coords.longitude, accuracy: pos.coords.accuracy }),
      () => { setMeProblem(en ? 'Your location was not allowed. You can allow it in the browser settings.' : 'لم يُسمح بموقعك. يمكنك السماح به من إعدادات المتصفح.'); if (watch.current !== null) navigator.geolocation.clearWatch(watch.current); watch.current = null; },
      { enableHighAccuracy: true, maximumAge: 10000, timeout: 20000 });
  }

  const p = view?.position || null;
  const apart = p && me ? distanceText(distanceM(p, me), lang) : '';
  const links = p ? mapAppLinks(p.latitude, p.longitude, view!.plate, platform, lang) : [];

  return <main className="nq-share" dir={en ? 'ltr' : 'rtl'}>
    <header className="nq-share-head">
      <div><b dir="ltr">{view?.plate || (en ? 'Live location' : 'الموقع المباشر')}</b>{view && <span>{[view.make_model, view.company].filter(Boolean).join(' · ')}</span>}</div>
      <button type="button" className="nq-share-lang" onClick={() => setLang(en ? 'ar' : 'en')}>{en ? 'العربية' : 'English'}</button>
    </header>
    {problem && !view && <section className="nq-share-gone"><h1>{en ? 'Not available' : 'غير متاح'}</h1><p>{problem}</p></section>}
    {view && <>
      <div className="nq-share-map"><iframe ref={frame} title={en ? 'Vehicle on the map' : 'المركبة على الخريطة'} srcDoc={html} sandbox="allow-scripts"/></div>
      <section className="nq-share-card">
        {view.privacy ? <p className="nq-share-note">{en ? 'The location is hidden for now.' : 'الموقع مخفي حالياً.'}</p>
          : !p ? <p className="nq-share-note">{en ? 'No position yet. This page updates by itself.' : 'لا يوجد موقع بعد. الصفحة تتحدث تلقائياً.'}</p>
          : <div className="nq-share-status">
              <span className={`nq-share-dot is-${view.motion}`}/>
              <b>{motionText(view.motion, lang)}</b>
              {p.speed_kmh !== null && <span>{p.speed_kmh} {en ? 'km/h' : 'كم/س'}</span>}
              <span>{ageText(p.age_seconds, lang)}</span>
              {apart && <span className="nq-share-apart">{apart}</span>}
            </div>}
        {view.driver_name && <p className="nq-share-driver">{en ? 'Driver' : 'السائق'}: {view.driver_name}</p>}
        {problem && <p className="nq-share-warn">{problem}</p>}
        <div className="nq-share-actions">
          <button type="button" onClick={showMe}>{me ? (en ? 'Show both' : 'إظهار الاثنين') : (en ? 'Show my location' : 'أظهر موقعي')}</button>
          {p && <button type="button" onClick={() => send({ center: 'vehicle' })}>{en ? 'Center on vehicle' : 'توسيط المركبة'}</button>}
        </div>
        {meProblem && <p className="nq-share-warn">{meProblem}</p>}
        {links.length > 0 && <>
          <h2>{en ? 'Open in a map app' : 'افتح في تطبيق خرائط'}</h2>
          <div className="nq-share-apps">
            {links.map(l => <a key={l.key} href={l.href} target={l.key === 'geo' ? undefined : '_blank'} rel="noopener noreferrer">{l.label}</a>)}
            <button type="button" onClick={() => { void navigator.clipboard?.writeText(coordinatesText(p!.latitude, p!.longitude)).then(() => { setCopied(true); window.setTimeout(() => setCopied(false), 2000); }); }}>
              {copied ? (en ? 'Copied' : 'تم النسخ') : (en ? 'Copy coordinates (Hudhud…)' : 'نسخ الإحداثيات (هدهد…)')}</button>
          </div>
          <p className="nq-share-small">{en ? 'A map app shows the place at the moment you open it; this page keeps following the vehicle.' : 'تطبيق الخرائط يعرض المكان لحظة فتحه، وهذه الصفحة تبقى تتابع المركبة.'}</p>
        </>}
        <p className="nq-share-small">{en ? `This link ends ${untilText(view.expires_at, lang)}.` : `ينتهي هذا الرابط ${untilText(view.expires_at, lang)}.`} {me && (en ? 'Your location stays on this phone; it is not sent to anyone.' : 'موقعك يبقى في جوالك ولا يُرسل لأحد.')}</p>
      </section>
    </>}
    <footer className="nq-share-foot">Nuqati · <a href="/privacy-policy">{en ? 'Privacy' : 'الخصوصية'}</a></footer>
  </main>;
}
