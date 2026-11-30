import { useEffect, useMemo, useRef, useState } from 'react';
import { Ban, Eye } from 'lucide-react';
import RowMenu from './RowMenu';
import './service-records.css';
import {
  ACCEPT, CATEGORIES, DETAIL_MAX, KINDS, MAX_FILES_PER_RECORD, MAX_FILE_BYTES, REASON_MAX, SHRINK_ATTEMPTS,
  blankDraft, categoryText, filesProblem, filterRecords, formatSize, isImage, isoToday, kindText, recordPayload, recordProblem,
  recordedByText, shrinkPlan, summarize, voidProblem, warrantyText,
  type Attachment, type Draft, type Filter, type Lang, type RecordItem,
} from './serviceRecordsUi';

type Request = (path: string, options?: RequestInit) => Promise<any>;
type VehicleLite = { id: number; company_id: number; plate_number: string; make_model: string; odometer_km: number | null };
type DriverLite = { id: number; company_id: number; full_name: string };
type FileRow = { id: number; category: string; mime_type: string; size_bytes: number; created_at: string };
type Props = {
  request: Request; lang: Lang; token: string; api: string; vehicles: VehicleLite[]; drivers: DriverLite[];
  /** The vehicle chosen in the Maintenance panel above ('' = none) and the active company ('' = none). */
  vehicleId: string; companyId: string; today?: string;
};

// ---- files: a photo is shrunk in the browser, a PDF is sent as it is -----------------------------------------------------

function readBase64(blob: Blob): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onerror = () => reject(new Error('The file could not be read'));
    reader.onload = () => resolve(String(reader.result).split(',')[1] || '');
    reader.readAsDataURL(blob);
  });
}

async function photoToJpeg(file: File): Promise<Blob> {
  let bitmap: ImageBitmap;
  try { bitmap = await createImageBitmap(file); } catch { throw new Error('The photo could not be opened'); }
  try {
    for (let attempt = 0; attempt < SHRINK_ATTEMPTS; attempt += 1) {
      const plan = shrinkPlan(bitmap.width, bitmap.height, attempt);
      const canvas = document.createElement('canvas');
      canvas.width = plan.width; canvas.height = plan.height;
      const context = canvas.getContext('2d');
      if (!context) throw new Error('The photo could not be prepared');
      context.fillStyle = '#ffffff'; // a PNG with a transparent background becomes white, not black
      context.fillRect(0, 0, plan.width, plan.height);
      context.drawImage(bitmap, 0, 0, plan.width, plan.height);
      const blob = await new Promise<Blob | null>((resolve) => canvas.toBlob(resolve, 'image/jpeg', plan.quality));
      if (blob && blob.size <= MAX_FILE_BYTES) return blob;
    }
  } finally { bitmap.close(); }
  throw new Error('The photo is too large even after it was made smaller');
}

async function prepare(files: File[], category: string): Promise<Attachment[]> {
  const out: Attachment[] = [];
  for (const file of files) {
    if (file.type === 'application/pdf') out.push({ category, mime_type: file.type, data_base64: await readBase64(file) });
    else if (file.size <= MAX_FILE_BYTES) out.push({ category, mime_type: file.type, data_base64: await readBase64(file) });
    else out.push({ category, mime_type: 'image/jpeg', data_base64: await readBase64(await photoToJpeg(file)) });
  }
  return out;
}

export default function ServiceRecords({ request, lang, token, api, vehicles, drivers, vehicleId, companyId, today: todayProp }: Props) {
  const ar = lang === 'ar';
  const today = todayProp || isoToday();
  const scopeQuery = vehicleId ? `?vehicle_id=${encodeURIComponent(vehicleId)}` : companyId ? `?company_id=${encodeURIComponent(companyId)}` : '';
  const [items, setItems] = useState<RecordItem[]>([]);
  const [loaded, setLoaded] = useState(false);
  const [filter, setFilter] = useState<Filter>({ kind: '', onlyNeedInvoice: false, showVoided: false });
  const [draft, setDraft] = useState<Draft>(() => blankDraft(vehicleId, today));
  const [category, setCategory] = useState('invoice');
  const [picked, setPicked] = useState<File[]>([]);
  const [pickKey, setPickKey] = useState(0);
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState('');
  const [selected, setSelected] = useState<number | null>(null);
  const [files, setFiles] = useState<FileRow[]>([]);
  const [more, setMore] = useState<File[]>([]);
  const [moreKey, setMoreKey] = useState(0);
  const [moreCategory, setMoreCategory] = useState('invoice');
  const [reason, setReason] = useState('');
  const [preview, setPreview] = useState<{ id: number; url: string } | null>(null);
  const previewRef = useRef<string>('');
  const latest = useRef(0);
  const fail = (e: unknown) => setNote(e instanceof Error ? e.message : String(e));

  const plateOf = (id: number) => vehicles.find((v) => v.id === id)?.plate_number || String(id);
  const formVehicle = vehicles.find((v) => String(v.id) === draft.vehicleId) || null;
  const currentKm = formVehicle ? formVehicle.odometer_km : null;
  const formDrivers = drivers.filter((d) => !formVehicle || d.company_id === formVehicle.company_id);
  const problem = recordProblem(draft, currentKm, today, lang);
  const pickedProblem = picked.length ? filesProblem(picked, 0, lang) : '';
  const shown = useMemo(() => filterRecords(items, filter), [items, filter]);
  const totals = useMemo(() => summarize(items), [items]);
  const record = selected == null ? null : items.find((i) => i.id === selected) || null;

  function dropPreview() {
    if (previewRef.current) URL.revokeObjectURL(previewRef.current);
    previewRef.current = '';
    setPreview(null);
  }
  useEffect(() => () => { if (previewRef.current) URL.revokeObjectURL(previewRef.current); }, []);

  async function reload(keep?: number | null) {
    const mine = ++latest.current;
    if (!scopeQuery) { setItems([]); setLoaded(false); return; }
    try {
      const list = await request('/api/v1/service-records' + scopeQuery);
      if (mine !== latest.current) return; // the vehicle was changed meanwhile: this answer is for the old one
      setItems(list.items || []);
      setLoaded(true);
    } catch (e) { if (mine === latest.current) fail(e); }
    if (keep != null && mine === latest.current) await loadFiles(keep);
  }
  async function loadFiles(id: number) {
    try {
      const list = await request(`/api/v1/service-records/${id}/attachments`);
      setFiles(list.items || []);
    } catch (e) { setFiles([]); fail(e); }
  }

  useEffect(() => {
    setSelected(null); setFiles([]); dropPreview(); setNote(''); setReason('');
    setDraft((old) => ({ ...old, vehicleId }));
    void reload();
  }, [scopeQuery]);

  function open(id: number) {
    setSelected(id); setFiles([]); dropPreview(); setMore([]); setMoreKey((k) => k + 1); setReason(''); setNote('');
    void loadFiles(id);
  }

  async function save(e: React.FormEvent) {
    e.preventDefault();
    if (problem || pickedProblem || busy) return;
    setBusy(true); setNote('');
    try {
      const attachments = await prepare(picked, category);
      const made = await request('/api/v1/service-records', { method: 'POST', body: JSON.stringify(recordPayload(draft, attachments)) });
      const message = ar
        ? `تم الحفظ${attachments.length ? '.' : ' بلا فاتورة. يمكنك إضافتها لاحقًا.'}${made.schedule_updated ? ' وتم تحديث تذكير الصيانة.' : ''}`
        : `Saved${attachments.length ? '.' : ' without an invoice. You can add it later.'}${made.schedule_updated ? ' The maintenance reminder was moved up.' : ''}`;
      setDraft(blankDraft(draft.vehicleId, today)); setPicked([]); setPickKey((k) => k + 1);
      await reload();
      open(made.id);
      setNote(message);
    } catch (err) { fail(err); } finally { setBusy(false); }
  }

  async function addFiles() {
    if (!record || busy) return;
    const trouble = filesProblem(more, record.files, lang);
    if (trouble) { setNote(trouble); return; }
    setBusy(true); setNote('');
    try {
      const attachments = await prepare(more, moreCategory);
      await request(`/api/v1/service-records/${record.id}/attachments`, { method: 'POST', body: JSON.stringify({ attachments }) });
      setMore([]); setMoreKey((k) => k + 1);
      await reload(record.id);
      setNote(ar ? 'تمت إضافة الملفات.' : 'Files added.');
    } catch (err) { fail(err); } finally { setBusy(false); }
  }

  async function voidIt() {
    if (!record || busy) return;
    const trouble = voidProblem(reason, lang);
    if (trouble) { setNote(trouble); return; }
    setBusy(true); setNote('');
    try {
      await request(`/api/v1/service-records/${record.id}/void`, { method: 'POST', body: JSON.stringify({ reason: reason.trim() }) });
      setReason('');
      await reload(record.id);
      setNote(ar ? 'تم إلغاء السجل وبقي في التاريخ مع السبب.' : 'The record was voided. It stays in the history with the reason.');
    } catch (err) { fail(err); } finally { setBusy(false); }
  }

  async function openFile(row: FileRow) {
    if (!record) return;
    setNote('');
    try {
      const r = await fetch(`${api}/api/v1/service-records/${record.id}/attachments/${row.id}`, { headers: { Authorization: `Bearer ${token}` }, cache: 'no-store' });
      if (!r.ok) throw new Error(ar ? 'لا يمكن فتح الملف' : 'The file cannot be opened');
      const blob = await r.blob();
      if (isImage(row.mime_type)) {
        dropPreview();
        const url = URL.createObjectURL(blob);
        previewRef.current = url;
        setPreview({ id: row.id, url });
      } else {
        const url = URL.createObjectURL(blob);
        const link = document.createElement('a');
        link.href = url; link.download = `service-${record.id}-${row.id}.pdf`;
        link.click();
        window.setTimeout(() => URL.revokeObjectURL(url), 2000);
      }
    } catch (err) { fail(err); }
  }

  const change = (patch: Partial<Draft>) => setDraft((old) => ({ ...old, ...patch }));
  const chosenFile = (list: FileList | null) => Array.from(list || []);

  if (!scopeQuery) {
    return <section className="panel nq-svc" dir={ar ? 'rtl' : 'ltr'}>
      <p className="nq-svc-hint">{ar ? 'اختر سيارة من الأعلى، أو اختر شركة، لعرض الفواتير وسجل الصيانة.' : 'Choose a vehicle above, or a company, to see its invoices and service history.'}</p>
    </section>;
  }

  return <section className="panel nq-svc" dir={ar ? 'rtl' : 'ltr'} aria-label={ar ? 'الفواتير والضمان وسجل الصيانة' : 'Invoices, warranty and service history'}>
    <div className="nq-svc-heading">
      <div>
        <h3>{ar ? 'الفواتير والضمان وسجل الصيانة' : 'Invoices, warranty and service history'}</h3>
        <p>{ar ? 'كل ما تم على السيارة في مكان واحد: البطارية والإطارات وتغيير الزيت. السائق يسجّل البطارية والإطارات من التطبيق، وهنا يمكنك تسجيل ما تم بدون السائق أو إضافة الفاتورة والضمان لاحقًا.'
          : 'Everything done on the vehicle in one place: battery, tyres and oil changes. The driver records a battery or tyres from the app; here you record what was done without him, or add the invoice and warranty later.'}</p>
      </div>
    </div>

    <div className="nq-svc-chips" role="group" aria-label={ar ? 'ملخص' : 'Summary'}>
      <span className="nq-svc-chip">{ar ? 'السجلات' : 'Records'}: <strong>{totals.total}</strong></span>
      <button type="button" className={`nq-svc-chip nq-svc-warn${filter.onlyNeedInvoice ? ' on' : ''}`} aria-pressed={filter.onlyNeedInvoice} disabled={totals.needInvoice === 0 && !filter.onlyNeedInvoice}
        onClick={() => setFilter((f) => ({ ...f, onlyNeedInvoice: !f.onlyNeedInvoice }))}>
        {ar ? 'بلا فاتورة' : 'Need an invoice'}: <strong>{totals.needInvoice}</strong></button>
      <span className="nq-svc-chip">{ar ? 'ضمان ينتهي قريبًا' : 'Warranty ending soon'}: <strong>{totals.expiring}</strong></span>
      <span className="nq-svc-chip">{ar ? 'ضمان منتهٍ' : 'Warranty expired'}: <strong>{totals.expired}</strong></span>
    </div>

    <details className="nq-svc-new">
      <summary>{ar ? 'تسجيل خدمة جديدة (بطارية، إطارات، زيت…)' : 'Record a service (battery, tyres, oil…)'}</summary>
      <form className="nq-svc-form" onSubmit={save}>
        <label>{ar ? 'السيارة' : 'Vehicle'}
          <select name="vehicle" value={draft.vehicleId} onChange={(e) => change({ vehicleId: e.target.value, driverId: '' })}>
            <option value="">{ar ? '— اختر —' : '— Choose —'}</option>
            {vehicles.filter((v) => !companyId || String(v.company_id) === companyId || String(v.id) === draft.vehicleId).map((v) => <option key={v.id} value={v.id}>{v.plate_number} — {v.make_model}</option>)}
          </select></label>
        <label>{ar ? 'الخدمة' : 'Service'}
          <select name="kind" value={draft.kind} onChange={(e) => change({ kind: e.target.value })}>
            {KINDS.map((k) => <option key={k} value={k}>{kindText(k, lang)}</option>)}
          </select></label>
        <label>{ar ? 'قراءة العداد وقت الخدمة (كم)' : 'Odometer at the service (km)'}
          <input name="odometer" type="number" inputMode="numeric" min="0" step="1" value={draft.odometer} onChange={(e) => change({ odometer: e.target.value })} dir="ltr" />
          {currentKm != null && <small>{ar ? `عداد السيارة المسجل: ${Math.round(currentKm).toLocaleString('en-US')} كم` : `Recorded odometer: ${Math.round(currentKm).toLocaleString('en-US')} km`}</small>}</label>
        <label>{ar ? 'تاريخ الخدمة' : 'Service date'}
          <input name="servicedOn" type="date" value={draft.servicedOn} max={today} onChange={(e) => change({ servicedOn: e.target.value })} dir="ltr" /></label>
        <label>{ar ? 'مدة الضمان (أشهر)' : 'Warranty (months)'}
          <input name="warrantyMonths" type="number" inputMode="numeric" min="0" max="120" step="1" value={draft.warrantyMonths} onChange={(e) => change({ warrantyMonths: e.target.value })} dir="ltr" /></label>
        <label>{ar ? 'أو تاريخ نهاية الضمان' : 'Or the warranty end date'}
          <input name="warrantyUntil" type="date" value={draft.warrantyUntil} onChange={(e) => change({ warrantyUntil: e.target.value })} dir="ltr" />
          <small>{ar ? 'إن كتبتَ التاريخ فهو المعتمد.' : 'If both are given, the date is used.'}</small></label>
        <label>{ar ? 'السائق (اختياري)' : 'Driver (optional)'}
          <select name="driver" value={draft.driverId} onChange={(e) => change({ driverId: e.target.value })}>
            <option value="">{ar ? '— بدون —' : '— None —'}</option>
            {formDrivers.map((d) => <option key={d.id} value={d.id}>{d.full_name}</option>)}
          </select></label>
        <label className="nq-svc-wide">{ar ? 'ملاحظة قصيرة (اختياري)' : 'Short note (optional)'}
          <input name="detail" value={draft.detail} maxLength={DETAIL_MAX} onChange={(e) => change({ detail: e.target.value })} dir="auto" /></label>
        <label>{ar ? 'نوع الملفات' : 'What the files are'}
          <select name="category" value={category} onChange={(e) => setCategory(e.target.value)}>
            {CATEGORIES.map((c) => <option key={c} value={c}>{categoryText(c, lang)}</option>)}
          </select></label>
        <label>{ar ? 'الفاتورة أو بطاقة الضمان (صورة أو PDF)' : 'Invoice or warranty card (photo or PDF)'}
          <input key={pickKey} name="files" type="file" accept={ACCEPT} multiple onChange={(e) => setPicked(chosenFile(e.target.files))} />
          <small>{ar ? 'حتى ٣ ملفات. الصور تُصغَّر تلقائيًا.' : 'Up to 3 files. Photos are made smaller automatically.'}</small></label>
        <div className="nq-svc-actions nq-svc-wide">
          <button type="submit" className="primary" disabled={!!problem || !!pickedProblem || busy}>{busy ? (ar ? 'جارٍ الحفظ…' : 'Saving…') : ar ? 'حفظ' : 'Save'}</button>
          {(problem && (draft.odometer || draft.vehicleId)) ? <span className="nq-svc-hint" role="status">{problem}</span> : null}
          {pickedProblem ? <span className="nq-svc-hint" role="status">{pickedProblem}</span> : null}
        </div>
      </form>
    </details>

    {note && <div className="notice" role="status">{note}</div>}

    <div className="nq-svc-filters">
      <label>{ar ? 'الخدمة' : 'Service'}
        <select name="filterKind" value={filter.kind} onChange={(e) => setFilter((f) => ({ ...f, kind: e.target.value }))}>
          <option value="">{ar ? 'الكل' : 'All'}</option>
          {KINDS.map((k) => <option key={k} value={k}>{kindText(k, lang)}</option>)}
        </select></label>
      <label className="nq-svc-check"><input name="showVoided" type="checkbox" checked={filter.showVoided} onChange={(e) => setFilter((f) => ({ ...f, showVoided: e.target.checked }))} />
        {ar ? `إظهار الملغاة (${totals.voided})` : `Show voided (${totals.voided})`}</label>
    </div>

    <div className="table-wrap"><table className="nq-svc-table">
      <thead><tr>
        <th>{ar ? 'التاريخ' : 'Date'}</th>{!vehicleId && <th>{ar ? 'السيارة' : 'Vehicle'}</th>}<th>{ar ? 'الخدمة' : 'Service'}</th><th>{ar ? 'العداد' : 'Odometer'}</th>
        <th>{ar ? 'الضمان' : 'Warranty'}</th><th>{ar ? 'سجّلها' : 'Recorded by'}</th><th>{ar ? 'الملفات' : 'Files'}</th><th>{ar ? 'الحالة' : 'Status'}</th><th></th>
      </tr></thead>
      <tbody>
        {shown.map((r) => <tr key={r.id} className={`${r.voided ? 'nq-svc-void' : ''}${r.id === selected ? ' nq-svc-sel' : ''}`} data-record={r.id}>
          <td dir="ltr">{r.serviced_on}</td>
          {!vehicleId && <td dir="ltr">{plateOf(r.vehicle_id)}</td>}
          <td>{kindText(r.kind, lang)}{r.detail ? <small className="nq-svc-detail" dir="auto">{r.detail}</small> : null}</td>
          <td className="nq-svc-nowrap"><span dir="ltr">{Math.round(r.odometer_km).toLocaleString('en-US')}</span> {ar ? 'كم' : 'km'}</td>
          <td>{r.warranty_until ? <><span dir="ltr">{r.warranty_until}</span><small className={`nq-svc-tag nq-svc-${r.warranty_status}`}>{warrantyText(r.warranty_status, lang)}</small></> : <span className="nq-svc-none">{warrantyText('none', lang)}</span>}</td>
          <td>{recordedByText(r, lang)}</td>
          <td dir="ltr">{r.files}</td>
          <td>{r.voided ? <span className="nq-svc-tag nq-svc-expired">{ar ? 'ملغاة' : 'Voided'}</span>
            : r.needs_invoice ? <span className="nq-svc-tag nq-svc-expiring">{ar ? 'بلا فاتورة' : 'Needs invoice'}</span>
            : <span className="nq-svc-tag nq-svc-active">{ar ? 'مسجّلة' : 'Recorded'}</span>}</td>
          <td><RowMenu lang={lang} label={ar ? 'إجراءات السجل' : 'Record actions'} items={[
            { id: 'open', label: ar ? 'الملفات وإضافة فاتورة' : 'Files and add an invoice', icon: <Eye size={15} />, onSelect: () => open(r.id) },
            { id: 'void', label: ar ? 'إلغاء السجل' : 'Void this record', icon: <Ban size={15} />, danger: true, disabled: r.voided, onSelect: () => open(r.id) },
          ]} /></td>
        </tr>)}
      </tbody>
    </table>
      {loaded && shown.length === 0 && <div className="empty">{items.length === 0
        ? (ar ? 'لا توجد سجلات بعد. سجّل أول خدمة من الأعلى، أو انتظر أن يسجّلها السائق من التطبيق.' : 'No records yet. Record the first service above, or wait for the driver to add one from the app.')
        : (ar ? 'لا سجلات تطابق الفلاتر.' : 'No records match the filters.')}</div>}
    </div>

    {record && <div className="nq-svc-panel" role="region" aria-label={ar ? 'تفاصيل السجل' : 'Record details'}>
      <div className="nq-svc-heading">
        <div>
          <h4>{kindText(record.kind, lang)} · <span dir="ltr">{plateOf(record.vehicle_id)}</span> · <span dir="ltr">{record.serviced_on}</span></h4>
          <p>{recordedByText(record, lang)} · <span dir="ltr">{Math.round(record.odometer_km).toLocaleString('en-US')}</span> {ar ? 'كم' : 'km'}
            {record.warranty_until ? <> · {ar ? 'الضمان حتى' : 'Warranty until'} <span dir="ltr">{record.warranty_until}</span> ({warrantyText(record.warranty_status, lang)})</> : null}</p>
          {record.detail ? <p dir="auto">{record.detail}</p> : null}
        </div>
        <button type="button" className="refresh" onClick={() => { setSelected(null); setFiles([]); dropPreview(); }}>{ar ? 'إغلاق' : 'Close'}</button>
      </div>

      {record.voided && <div className="nq-svc-voidnote" role="status"><strong>{ar ? 'سجل ملغى' : 'Voided record'}</strong>{record.void_reason ? <span dir="auto"> — {record.void_reason}</span> : null}</div>}

      <h5>{ar ? 'الملفات' : 'Files'} <span dir="ltr">({files.length})</span></h5>
      {files.length === 0 && <p className="nq-svc-hint">{record.needs_invoice ? (ar ? 'لا توجد فاتورة لهذا السجل بعد.' : 'This record has no invoice yet.') : (ar ? 'لا توجد ملفات.' : 'No files.')}</p>}
      <ul className="nq-svc-files">
        {files.map((f) => <li key={f.id}>
          <span>{categoryText(f.category, lang)} · <span dir="ltr">{f.mime_type === 'application/pdf' ? 'PDF' : f.mime_type === 'image/png' ? 'PNG' : 'JPEG'} · {formatSize(f.size_bytes)}</span></span>
          <button type="button" className="refresh" onClick={() => { void openFile(f); }}>{isImage(f.mime_type) ? (ar ? 'عرض' : 'View') : (ar ? 'تنزيل' : 'Download')}</button>
        </li>)}
      </ul>
      {preview && <div className="nq-svc-preview"><img src={preview.url} alt={ar ? 'صورة الفاتورة' : 'Invoice photo'} /></div>}

      {!record.voided && files.length < MAX_FILES_PER_RECORD && <div className="nq-svc-add">
        <h5>{ar ? 'إضافة فاتورة أو ضمان' : 'Add an invoice or warranty'}</h5>
        <div className="nq-svc-form">
          <label>{ar ? 'نوع الملفات' : 'What the files are'}
            <select name="moreCategory" value={moreCategory} onChange={(e) => setMoreCategory(e.target.value)}>
              {CATEGORIES.map((c) => <option key={c} value={c}>{categoryText(c, lang)}</option>)}
            </select></label>
          <label>{ar ? 'الملفات (صورة أو PDF)' : 'Files (photo or PDF)'}
            <input key={moreKey} name="moreFiles" type="file" accept={ACCEPT} multiple onChange={(e) => setMore(chosenFile(e.target.files))} /></label>
          <div className="nq-svc-actions nq-svc-wide">
            <button type="button" className="primary" disabled={busy || more.length === 0} onClick={() => { void addFiles(); }}>{ar ? 'رفع الملفات' : 'Upload files'}</button>
            {more.length > 0 && filesProblem(more, files.length, lang) ? <span className="nq-svc-hint" role="status">{filesProblem(more, files.length, lang)}</span> : null}
          </div>
        </div>
      </div>}

      {!record.voided && <div className="nq-svc-add">
        <h5>{ar ? 'إلغاء هذا السجل' : 'Void this record'}</h5>
        <p className="nq-svc-hint">{ar ? 'للسجل الخاطئ فقط. يبقى في التاريخ مع السبب ولا يُحذف، ولا يعيد موعد الصيانة إلى الوراء.' : 'For a wrong record only. It stays in the history with the reason and is never deleted. The maintenance reminder is not moved back.'}</p>
        <div className="nq-svc-form">
          <label className="nq-svc-wide">{ar ? 'السبب (مطلوب)' : 'Reason (required)'}
            <input name="reason" value={reason} maxLength={REASON_MAX} onChange={(e) => setReason(e.target.value)} dir="auto" /></label>
          <div className="nq-svc-actions nq-svc-wide">
            <button type="button" className="danger" disabled={busy || !reason.trim()} onClick={() => { void voidIt(); }}>{ar ? 'إلغاء السجل' : 'Void the record'}</button>
          </div>
        </div>
      </div>}
    </div>}
  </section>;
}
