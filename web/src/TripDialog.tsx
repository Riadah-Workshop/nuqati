import { useEffect, useId, useRef } from 'react';
import { createPortal } from 'react-dom';
import { ChevronLeft, ChevronRight, Download, Play, Square, Trash2, X } from 'lucide-react';
import TripLiveMap, { type RouteData } from './TripLiveMap';
import {
  MAX_COMPARE, averageSpeedKmh, buildTimeline, formatDuration, minutesBetween, riyadhClock, riyadhDay, riyadhHourMinute, type Lang, type TripLike,
} from './tripDialogUi';
import { classLabel, isLargeClass } from './vehicleClasses';
import './trip-dialog.css';

// One window for one trip: the facts of the trip (when, how far, how fast, what happened, in order) beside the map that replays it.
// It replaces three separate blocks of Historical tracking (the list of recorded journeys with a map, "Journey playback" and the
// detailed register). Nothing here fetches anything: App.tsx loads the route and passes what is needed, so the window is easy to test.

export type DialogTrip = TripLike & { vehicle_id?: number | null };
export type DialogVehicle = { plate_number?: string; make_model?: string; vehicle_class?: string } | undefined;
export type MapLayers = { route: boolean; events: boolean; labels: boolean; direction: boolean };
export type CompareOption = { id: number; label: string };

type Props = {
  lang: Lang;
  trip: DialogTrip;
  vehicle: DialogVehicle;
  /** null while it is loading or when it could not be loaded. */
  route: RouteData | null;
  loading: boolean;
  /** Place of this trip in the list as shown (1-based) and the size of that list; onPrev/onNext are null at the ends. */
  position: number;
  total: number;
  onPrev: (() => void) | null;
  onNext: (() => void) | null;
  layers: MapLayers;
  onLayers: (next: MapLayers) => void;
  compareRoutes: RouteData[];
  compareOptions: CompareOption[];
  compareBusy: number[];
  onToggleCompare: (id: number) => void;
  /** "Play all": the filtered trips one after another, oldest first. */
  queue: { playing: boolean; position: number; length: number; canStart: boolean };
  onPlayQueue: () => void;
  onStopQueue: () => void;
  onPlaybackEnded: () => void;
  canDelete: boolean;
  onDeleteTrip: () => void;
  onDeleteEvent: (eventId: number) => void;
  onExportKml: () => void;
  onClose: () => void;
};

/** A date and a time on two lines ("30 Nov 2026" over "08:00"), both in Saudi time. */
function When({ iso, lang }: { iso: string | null | undefined; lang: Lang }) {
  const day = riyadhDay(iso, lang);
  if (day === '—') return <>—</>;
  return <><span className="nq-trip-day">{day}</span> <span className="nq-trip-time">{riyadhHourMinute(iso, lang)}</span></>;
}

const FOCUSABLE = 'button:not([disabled]),select:not([disabled]),input:not([disabled]),iframe,a[href],[tabindex]:not([tabindex="-1"])';

export default function TripDialog(props: Props) {
  const { lang, trip, vehicle, route, loading, layers, queue } = props;
  const ar = lang === 'ar';
  const t = (en: string, arabic: string) => (ar ? arabic : en);
  const titleId = useId();
  const box = useRef<HTMLDivElement>(null);
  const closeButton = useRef<HTMLButtonElement>(null);
  const latest = useRef(props);
  latest.current = props;

  // Open: focus goes in, the page behind stops scrolling and cannot be reached; close: everything goes back to how it was.
  useEffect(() => {
    const opener = document.activeElement as HTMLElement | null;
    const previousOverflow = document.body.style.overflow;
    const app = document.getElementById('root');
    document.body.style.overflow = 'hidden';
    if (app) app.setAttribute('inert', '');
    closeButton.current?.focus();
    return () => {
      document.body.style.overflow = previousOverflow;
      if (app) app.removeAttribute('inert');
      if (opener && document.contains(opener)) opener.focus();
    };
  }, []);

  // Esc closes; Tab and Shift+Tab go round inside the window instead of reaching the page behind it.
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') { event.stopPropagation(); latest.current.onClose(); return; }
      if (event.key !== 'Tab' || !box.current) return;
      const stops = Array.from(box.current.querySelectorAll<HTMLElement>(FOCUSABLE)).filter((el) => el.getClientRects().length > 0);
      if (!stops.length) return;
      const active = document.activeElement;
      const first = stops[0];
      const last = stops[stops.length - 1];
      if (!active || !box.current.contains(active)) { event.preventDefault(); first.focus(); }
      else if (event.shiftKey && active === first) { event.preventDefault(); last.focus(); }
      else if (!event.shiftKey && active === last) { event.preventDefault(); first.focus(); }
    };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, []);

  const now = Date.now();
  const minutes = minutesBetween(trip.started_at, route?.ended_at ?? trip.ended_at, now);
  const distance = Number(route?.distance_km ?? trip.distance_km ?? 0);
  const maxSpeed = route?.max_speed_kmh ?? trip.max_speed_kmh ?? null;
  const average = averageSpeedKmh(distance, minutes);
  const events = route ? route.violations.length : Array.isArray(trip.violations) ? trip.violations.length : Number(trip.event_count || 0);
  const running = (route?.status ?? trip.status) === 'active';
  const timeline = route ? buildTimeline(route, lang) : [];
  const canDeleteHere = props.canDelete && !running;
  const plate = vehicle?.plate_number || `#${trip.vehicle_id ?? '—'}`;
  const km = t('km', 'كم');
  const PrevIcon = ar ? ChevronRight : ChevronLeft;
  const NextIcon = ar ? ChevronLeft : ChevronRight;
  const otherRoutes = route ? props.compareRoutes.filter((other) => other.trip_id !== route.trip_id) : props.compareRoutes;

  return createPortal(
    <div className="nq-trip-overlay" onMouseDown={(event) => { if (event.target === event.currentTarget) props.onClose(); }}>
      <div className="nq-trip-dialog" role="dialog" aria-modal="true" aria-labelledby={titleId} dir={ar ? 'rtl' : 'ltr'} ref={box}>
        <header className="nq-trip-head">
          <div className="nq-trip-nav" role="group" aria-label={t('Move between trips', 'التنقل بين الرحلات')}>
            <button type="button" className="nq-trip-icon" disabled={!props.onPrev} onClick={() => props.onPrev?.()} aria-label={t('Previous trip', 'الرحلة السابقة')}><PrevIcon size={18} /></button>
            <span className="nq-trip-count" aria-live="polite">{props.position} / {props.total}</span>
            <button type="button" className="nq-trip-icon" disabled={!props.onNext} onClick={() => props.onNext?.()} aria-label={t('Next trip', 'الرحلة التالية')}><NextIcon size={18} /></button>
          </div>
          <div className="nq-trip-title">
            <h2 id={titleId}><bdi>{plate}</bdi><small> · <bdi>{trip.driver_name || t('Unknown driver', 'سائق غير معروف')}</bdi></small></h2>
            <div className="nq-trip-chips">
              <span className={'nq-trip-chip ' + (running ? 'is-running' : 'is-done')}>{running ? t('Active', 'جارية') : t('Completed', 'مكتملة')}</span>
              <span className="nq-trip-chip">{t('Trip', 'رحلة')} #{trip.id}</span>
              {vehicle?.vehicle_class && <span className={'nq-trip-chip' + (isLargeClass(vehicle.vehicle_class) ? ' is-heavy' : '')}>{t(classLabel(vehicle.vehicle_class, 'en'), classLabel(vehicle.vehicle_class, 'ar'))}</span>}
              {vehicle?.make_model && <span className="nq-trip-chip" dir="auto">{vehicle.make_model}</span>}
            </div>
          </div>
          <div className="nq-trip-head-actions">
            <button type="button" className="nq-trip-btn" disabled={!route?.points.length} onClick={props.onExportKml}><Download size={15} />{t('Export KML', 'تصدير KML')}</button>
            <button type="button" className="nq-trip-icon" ref={closeButton} onClick={props.onClose} aria-label={t('Close', 'إغلاق')}><X size={18} /></button>
          </div>
        </header>

        <div className="nq-trip-body">
          <section className="nq-trip-details" aria-label={t('Trip details', 'تفاصيل الرحلة')}>
            <dl className="nq-trip-tiles">
              <div><dt>{t('Start', 'البداية')}</dt><dd><When iso={trip.started_at} lang={lang} /></dd></div>
              <div><dt>{t('Stop', 'النهاية')}</dt><dd>{running || !(route?.ended_at ?? trip.ended_at) ? t('In progress', 'جارية') : <When iso={route?.ended_at ?? trip.ended_at} lang={lang} />}</dd></div>
              <div><dt>{t('Duration', 'المدة')}</dt><dd>{formatDuration(minutes, lang)}</dd></div>
              <div><dt>{t('Distance', 'المسافة')}</dt><dd>{distance.toFixed(2)} <small>{km}</small></dd></div>
              <div><dt>{t('Max speed', 'السرعة القصوى')}</dt><dd>{maxSpeed == null ? '—' : <>{Number(maxSpeed).toFixed(0)} <small>{t('km/h', 'كم/س')}</small></>}</dd></div>
              <div><dt>{t('Average speed', 'متوسط السرعة')}</dt><dd>{average == null ? '—' : <>{average.toFixed(0)} <small>{t('km/h', 'كم/س')}</small></>}</dd></div>
              <div className={events > 0 ? 'is-alert' : ''}><dt>{t('Safety events', 'أحداث السلامة')}</dt><dd>{events}</dd></div>
              <div><dt>{t('GPS points', 'نقاط GPS')}</dt><dd>{route ? route.points.length.toLocaleString('en-US') : '…'}</dd></div>
            </dl>

            <div className="nq-trip-block">
              <h3>{t('Timeline', 'الخط الزمني')}</h3>
              {!route && <p className="nq-trip-quiet">{loading ? t('Loading the recorded route…', 'جار تحميل المسار المسجل…') : t('The route could not be loaded.', 'تعذر تحميل المسار.')}</p>}
              {route && (
                <ol className="nq-trip-timeline">
                  {timeline.map((item) => (
                    <li key={item.key} className={'is-' + item.kind}>
                      <span className="nq-trip-dot" aria-hidden="true" />
                      <div>
                        <strong dir="auto">{item.label}{item.detail && item.kind === 'event' ? <span className="nq-trip-value"> · {item.detail}</span> : null}</strong>
                        <small><bdi className="nq-trip-clock">{riyadhClock(item.at, lang)}</bdi>{item.detail && item.kind !== 'event' ? <> · <bdi dir="ltr">{item.detail}</bdi></> : null}</small>
                      </div>
                      {item.kind === 'event' && item.eventId != null && canDeleteHere && (
                        <button type="button" className="nq-trip-icon is-danger" onClick={() => props.onDeleteEvent(item.eventId as number)} aria-label={t(`Delete event #${item.eventId}`, `حذف الحدث #${item.eventId}`)}><Trash2 size={14} /></button>
                      )}
                    </li>
                  ))}
                </ol>
              )}
              {route && route.violations.length === 0 && <p className="nq-trip-quiet">{t('No safety events were recorded for this trip.', 'لم تُسجَّل أحداث سلامة لهذه الرحلة.')}</p>}
              {route?.truncated && <p className="nq-trip-quiet">{t('Only the first 10,000 GPS points are drawn.', 'تُعرض أول ١٠٠٠٠ نقطة GPS فقط.')}</p>}
            </div>

            <div className="nq-trip-block">
              <h3>{t('Compare with other trips', 'مقارنة مع رحلات أخرى')}</h3>
              <div className="nq-trip-compare">
                <select aria-label={t('Add a trip to the map', 'أضف رحلة إلى الخريطة')} value="" disabled={otherRoutes.length >= MAX_COMPARE || props.compareOptions.length === 0} onChange={(event) => { const id = Number(event.target.value); if (id) props.onToggleCompare(id); }}>
                  <option value="">{otherRoutes.length >= MAX_COMPARE ? t(`Maximum ${MAX_COMPARE} reached`, `بلغت الحد الأقصى ${MAX_COMPARE}`) : t('Add a trip to the map…', 'أضف رحلة إلى الخريطة…')}</option>
                  {props.compareOptions.map((option) => <option key={option.id} value={option.id}>{option.label}</option>)}
                </select>
                {props.compareBusy.length > 0 && <span className="nq-trip-quiet" role="status">{t('Loading…', 'جار التحميل…')}</span>}
              </div>
              {otherRoutes.length > 0 && (
                <ul className="nq-trip-chiplist" aria-label={t('Trips drawn beside this one', 'رحلات مرسومة بجانب هذه الرحلة')}>
                  {otherRoutes.map((other) => (
                    <li key={other.trip_id}><span>#{other.trip_id}</span><button type="button" onClick={() => props.onToggleCompare(other.trip_id)} aria-label={t(`Remove trip ${other.trip_id} from the map`, `إزالة الرحلة ${other.trip_id} من الخريطة`)}><X size={12} /></button></li>
                  ))}
                </ul>
              )}
            </div>

            <div className="nq-trip-block">
              <h3>{t('Map layers', 'طبقات الخريطة')}</h3>
              <div className="nq-trip-layers">
                {([['route', 'Route', 'المسار'], ['events', 'Events', 'الأحداث'], ['labels', 'Labels', 'التسميات'], ['direction', 'Direction', 'الاتجاه']] as const).map(([key, en, arabic]) => (
                  <label key={key}><input type="checkbox" checked={layers[key]} onChange={(event) => props.onLayers({ ...layers, [key]: event.target.checked })} />{t(en, arabic)}</label>
                ))}
              </div>
            </div>

            <div className="nq-trip-block">
              <h3>{t('Replay', 'إعادة التشغيل')}</h3>
              <p className="nq-trip-quiet">{t('Play this trip with the controls on the map. To watch every trip in the list one after another, oldest first, start the series here.', 'شغّل هذه الرحلة من أدوات الخريطة. ولمشاهدة كل رحلات القائمة تباعًا من الأقدم، ابدأ التشغيل المتتابع من هنا.')}</p>
              {queue.playing
                ? <button type="button" className="nq-trip-btn is-stop" onClick={props.onStopQueue}><Square size={14} />{t('Stop', 'إيقاف')} · {queue.position} / {queue.length}</button>
                : <button type="button" className="nq-trip-btn is-primary" disabled={!queue.canStart || loading} onClick={props.onPlayQueue}><Play size={14} />{t(`Play all ${queue.length} trips`, `تشغيل كل الرحلات (${queue.length})`)}</button>}
            </div>

            {canDeleteHere && (
              <div className="nq-trip-block nq-trip-danger-zone">
                <button type="button" className="nq-trip-btn danger" onClick={props.onDeleteTrip}><Trash2 size={14} />{t('Permanently delete this trip', 'حذف هذه الرحلة نهائيًا')}</button>
              </div>
            )}
          </section>

          <section className="nq-trip-map" aria-label={t('Route map', 'خريطة المسار')} aria-busy={loading}>
            {loading && <div className="nq-trip-map-note" role="status">{t('Loading recorded route…', 'جار تحميل المسار المسجل…')}</div>}
            {!loading && !route && <div className="nq-trip-map-note">{t('The route could not be loaded.', 'تعذر تحميل المسار.')}</div>}
            {!loading && route && route.points.length === 0 && <div className="nq-trip-map-note">{t('No GPS readings were recorded for this trip.', 'لم تُسجَّل قراءات GPS لهذه الرحلة.')}</div>}
            {!loading && route && route.points.length > 0 && (
              <TripLiveMap fill route={route} lang={lang} autoPlay={queue.playing} onPlaybackEnded={props.onPlaybackEnded} layers={layers} overlayRoutes={otherRoutes} />
            )}
          </section>
        </div>
      </div>
    </div>,
    document.body,
  );
}
