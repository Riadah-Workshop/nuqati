import { ArrowUpDown, Play, Route, Search, Trash2, UserRound, X } from 'lucide-react';
import RowMenu from './RowMenu';
import { eventCountOf, formatDuration, minutesBetween, nextSort, riyadhDate, type Lang, type SortDir, type SortKey, type TripLike } from './tripDialogUi';
import { isLargeClass } from './vehicleClasses';
import './trip-dialog.css';

// The list of trips in Historical tracking: one table (a card per trip on a phone). A click, Enter on the trip number or the
// three-dot menu opens the trip dialog (src/TripDialog.tsx). Filtering and sorting are done by the caller; this only draws.

export type TableTrip = TripLike & { vehicle_id?: number | null };
export type TableVehicle = { plate_number?: string; make_model?: string; vehicle_class?: string } | undefined;
export type TripSort = { key: SortKey; dir: SortDir };

type Props = {
  lang: Lang;
  trips: TableTrip[];
  /** How many trips are loaded before the filters (for "12 of 340"). */
  loaded: number;
  vehicleFor: (trip: TableTrip) => TableVehicle;
  search: string;
  onSearch: (text: string) => void;
  sort: TripSort;
  onSort: (next: TripSort) => void;
  onOpen: (id: number) => void;
  onPlay: () => void;
  playDisabled: boolean;
  /** null = this person may not delete trips. */
  onDelete: ((id: number, status: string) => void) | null;
  /** Mark a driving trip as made as a passenger (the driver forgot the button). null = this person may not. */
  onPassenger?: ((id: number) => void) | null;
  onResetFilters: () => void;
};

const COLUMNS: Array<[SortKey | null, string, string]> = [
  [null, 'Trip', 'الرحلة'], ['driver', 'Driver', 'السائق'], ['vehicle', 'Vehicle', 'المركبة'], ['started_at', 'Start · Saudi time', 'البداية · السعودية'],
  [null, 'Stop · Saudi time', 'النهاية · السعودية'], ['duration', 'Duration', 'المدة'], ['distance_km', 'Distance', 'المسافة'],
  ['max_speed_kmh', 'Max speed', 'السرعة القصوى'], ['events', 'Events', 'الأحداث'], [null, 'Status', 'الحالة'], [null, 'Actions', 'الإجراءات'],
];

export default function TripsTable(props: Props) {
  const { lang, trips, sort } = props;
  const t = (en: string, ar: string) => (lang === 'ar' ? ar : en);
  const now = Date.now();
  return (
    <section className="nq-trips" aria-label={t('Recorded trips', 'الرحلات المسجلة')}>
      <div className="nq-trips-toolbar">
        <div className="nq-trips-heading">
          <h3>{t('Recorded trips', 'الرحلات المسجلة')}</h3>
          <small>{t(`${trips.length} of ${props.loaded} loaded trips · open a trip to see its details and route`, `${trips.length} من أصل ${props.loaded} رحلة محمّلة · افتح رحلة لعرض تفاصيلها ومسارها`)}</small>
        </div>
        <div className="nq-trips-search">
          <Search size={16} />
          <input aria-label={t('Search history by trip, plate or driver', 'البحث برقم الرحلة أو اللوحة أو السائق')} placeholder={t('Search trip, plate or driver…', 'ابحث عن رحلة أو لوحة أو سائق…')} value={props.search} onChange={(event) => props.onSearch(event.target.value)} />
          {props.search && <button type="button" aria-label={t('Clear history search', 'مسح البحث')} onClick={() => props.onSearch('')}><X size={15} /></button>}
        </div>
        <button type="button" className="primary nq-trips-play" disabled={props.playDisabled} onClick={props.onPlay}><Play size={15} />{t('Play filtered trips', 'تشغيل الرحلات المطابقة')}</button>
      </div>

      {trips.length === 0 ? (
        <div className="nq-trips-empty">
          <Search size={26} />
          <strong>{t('No matching trips', 'لا توجد رحلات مطابقة')}</strong>
          <span>{t('Try another status, clear your search or broaden the date range.', 'غيّر الحالة أو امسح البحث أو وسّع النطاق الزمني.')}</span>
          <button type="button" className="refresh" onClick={props.onResetFilters}>{t('Show available trips', 'عرض الرحلات المتاحة')}</button>
        </div>
      ) : (
        <div className="nq-trips-table-wrap">
          <table className="nq-trips-table">
            <thead>
              <tr>
                {COLUMNS.map(([key, en, ar]) => (
                  <th key={en} scope="col" aria-sort={key && sort.key === key ? (sort.dir === 'asc' ? 'ascending' : 'descending') : undefined}>
                    {key ? <button type="button" onClick={() => props.onSort(nextSort(sort, key))}>{t(en, ar)}<ArrowUpDown size={12} /></button> : <span>{t(en, ar)}</span>}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {trips.map((trip) => {
                const vehicle = props.vehicleFor(trip);
                const events = eventCountOf(trip);
                const running = trip.status === 'active';
                const items = [
                  { id: 'open', label: t('Open details and route', 'فتح التفاصيل والمسار'), icon: <Route size={15} />, onSelect: () => props.onOpen(trip.id) },
                  ...(props.onPassenger ? [{ id: 'passenger', label: t('Mark as a passenger trip', 'تحديد كرحلة راكب'), icon: <UserRound size={15} />, onSelect: () => props.onPassenger?.(trip.id) }] : []),
                  ...(props.onDelete && !running ? [{ id: 'delete', label: t('Delete trip', 'حذف الرحلة'), icon: <Trash2 size={15} />, danger: true, onSelect: () => props.onDelete?.(trip.id, trip.status ?? '') }] : []),
                ];
                return (
                  <tr key={trip.id} className="nq-trips-row" onClick={() => props.onOpen(trip.id)}>
                    <td data-label={t('Trip', 'الرحلة')}><button type="button" className="nq-trips-open" onClick={(event) => { event.stopPropagation(); props.onOpen(trip.id); }} aria-label={t(`Open trip ${trip.id}`, `فتح الرحلة ${trip.id}`)}>#{trip.id}</button></td>
                    <td data-label={t('Driver', 'السائق')} dir="auto">{trip.driver_name || '—'}</td>
                    <td data-label={t('Vehicle', 'المركبة')} dir="auto">
                      <span className="nq-trips-plate">
                        <span>{vehicle?.plate_number || '—'}{vehicle?.vehicle_class && <span className={'nq-trips-class' + (isLargeClass(vehicle.vehicle_class) ? ' is-heavy' : '')}>{vehicle.vehicle_class}</span>}</span>
                        {vehicle?.make_model && <small>{vehicle.make_model}</small>}
                      </span>
                    </td>
                    <td data-label={t('Start', 'البداية')}>{riyadhDate(trip.started_at, lang)}</td>
                    <td data-label={t('Stop', 'النهاية')}>{trip.ended_at ? riyadhDate(trip.ended_at, lang) : t('In progress', 'جارية')}</td>
                    <td data-label={t('Duration', 'المدة')}>{formatDuration(minutesBetween(trip.started_at, trip.ended_at, now), lang)}</td>
                    <td data-label={t('Distance', 'المسافة')}>{Number(trip.distance_km || 0).toFixed(2)} {t('km', 'كم')}</td>
                    <td data-label={t('Max speed', 'السرعة القصوى')}>{trip.max_speed_kmh == null ? '—' : `${Number(trip.max_speed_kmh).toFixed(0)} ${t('km/h', 'كم/س')}`}</td>
                    <td data-label={t('Events', 'الأحداث')}><span className={events > 0 ? 'nuqati-violation-count is-alert' : 'nuqati-violation-count'}>{events}</span></td>
                    <td data-label={t('Status', 'الحالة')}><span className={'nuqati-trip-status ' + (running ? 'is-active' : 'is-completed')}>{running ? t('Active', 'جارية') : t('Completed', 'مكتملة')}</span></td>
                    <td onClick={(event) => event.stopPropagation()}><RowMenu lang={lang} label={t(`Actions for trip ${trip.id}`, `إجراءات الرحلة ${trip.id}`)} items={items} /></td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
