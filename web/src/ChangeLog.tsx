import { Fragment, useEffect, useMemo, useState } from 'react';
import { ChevronDown, RefreshCw, Search } from 'lucide-react';
import { actionLabel, fieldLabel, fieldRows, summary, tableLabel, valueText, whoText, type ChangeRow, type Lang } from './changeLogUi';
import './change-log.css';

// The change log page: what changed in the database, and who changed it. The rows are written by the database itself
// (docs/CHANGE_LOG.md); this page only reads them. Newest first, 100 at a time.

type Request = (path: string, options?: RequestInit) => Promise<any>;

const PAGE = 100;

function localTime(value: string, lang: Lang): string {
  const at = new Date(value);
  return Number.isNaN(at.getTime()) ? value : at.toLocaleString(lang === 'en' ? 'en-GB' : 'ar-SA', { dateStyle: 'medium', timeStyle: 'medium' });
}

export default function ChangeLog({ request, lang }: { request: Request; lang: Lang }) {
  const t = (en: string, ar: string) => (lang === 'en' ? en : ar);
  const [rows, setRows] = useState<ChangeRow[]>([]);
  const [tables, setTables] = useState<string[]>([]);
  const [table, setTable] = useState('');
  const [action, setAction] = useState('');
  const [search, setSearch] = useState('');
  const [from, setFrom] = useState('');
  const [to, setTo] = useState('');
  const [applied, setApplied] = useState({ table: '', action: '', search: '', from: '', to: '' });
  const [open, setOpen] = useState<number | null>(null);
  const [more, setMore] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  const query = useMemo(() => {
    const q = new URLSearchParams({ limit: String(PAGE) });
    if (applied.table) q.set('table', applied.table);
    if (applied.action) q.set('action', applied.action);
    if (applied.search.trim()) q.set('search', applied.search.trim());
    if (applied.from) q.set('since', new Date(`${applied.from}T00:00:00`).toISOString());
    if (applied.to) q.set('until', new Date(`${applied.to}T23:59:59.999`).toISOString());
    return q;
  }, [applied]);

  async function load(offset: number) {
    setBusy(true);
    try {
      const q = new URLSearchParams(query);
      q.set('offset', String(offset));
      const page = (await request(`/api/v1/change-log?${q}`)) as ChangeRow[];
      setRows((current) => (offset ? [...current, ...page] : page));
      setMore(page.length === PAGE);
      setError('');
      if (!offset) setOpen(null);
    } catch (problem) {
      setError(String(problem instanceof Error ? problem.message : problem));
    } finally {
      setBusy(false);
    }
  }

  useEffect(() => { void load(0); }, [query]);
  useEffect(() => { request('/api/v1/change-log/tables').then((names) => setTables(Array.isArray(names) ? names : [])).catch(() => setTables([])); }, []);

  const apply = () => setApplied({ table, action, search, from, to });
  const clear = () => { setTable(''); setAction(''); setSearch(''); setFrom(''); setTo(''); setApplied({ table: '', action: '', search: '', from: '', to: '' }); };
  const sortedTables = [...tables].sort((a, b) => tableLabel(a, lang).localeCompare(tableLabel(b, lang)));

  return (
    <section className="panel nq-changes" aria-label={t('Change log', 'سجل التغييرات')}>
      <form className="nq-changes-filters" onSubmit={(event) => { event.preventDefault(); apply(); }}>
        <label>{t('What', 'ماذا')}
          <select value={table} onChange={(event) => setTable(event.target.value)}>
            <option value="">{t('Everything', 'الكل')}</option>
            {sortedTables.map((name) => <option key={name} value={name}>{tableLabel(name, lang)}</option>)}
          </select>
        </label>
        <label>{t('Change', 'التغيير')}
          <select value={action} onChange={(event) => setAction(event.target.value)}>
            <option value="">{t('Any', 'أي تغيير')}</option>
            <option value="INSERT">{actionLabel('INSERT', lang)}</option>
            <option value="UPDATE">{actionLabel('UPDATE', lang)}</option>
            <option value="DELETE">{actionLabel('DELETE', lang)}</option>
          </select>
        </label>
        <label>{t('From', 'من')}<input type="date" value={from} max={to || undefined} onChange={(event) => setFrom(event.target.value)} /></label>
        <label>{t('To', 'إلى')}<input type="date" value={to} min={from || undefined} onChange={(event) => setTo(event.target.value)} /></label>
        <label className="nq-changes-search">{t('Search', 'بحث')}
          <span><Search size={15} aria-hidden="true" /><input type="search" maxLength={80} value={search} placeholder={t('Name, plate, value…', 'اسم، لوحة، قيمة…')} onChange={(event) => setSearch(event.target.value)} /></span>
        </label>
        <div className="nq-changes-buttons">
          <button type="submit" className="primary" disabled={busy}>{t('Show', 'عرض')}</button>
          <button type="button" className="refresh" onClick={clear} disabled={busy}>{t('Clear', 'مسح')}</button>
          <button type="button" className="refresh" onClick={() => void load(0)} disabled={busy} aria-label={t('Refresh', 'تحديث')} title={t('Refresh', 'تحديث')}><RefreshCw size={15} aria-hidden="true" /></button>
        </div>
      </form>
      {error && <div className="notice" role="alert">{error}</div>}
      <div className="table-wrap">
        <table className="nq-changes-table">
          <thead><tr><th>{t('When', 'متى')}</th><th>{t('Who', 'من')}</th><th>{t('Change', 'التغيير')}</th><th>{t('What', 'ماذا')}</th><th>{t('Fields', 'الحقول')}</th><th aria-label={t('Details', 'التفاصيل')} /></tr></thead>
          <tbody>
            {rows.map((row) => {
              const shown = open === row.id;
              return (
                <Fragment key={row.id}>
                  <tr className={shown ? 'is-open' : undefined}>
                    <td className="nq-changes-when">{localTime(row.changed_at, lang)}</td>
                    <td>{whoText(row, lang)}</td>
                    <td><span className={`nq-changes-action ${row.action.toLowerCase()}`}>{actionLabel(row.action, lang)}</span></td>
                    <td><strong>{tableLabel(row.table_name, lang)}</strong>{row.row_id && <span className="nq-changes-id" dir="ltr"> #{row.row_id}</span>}{row.company_name && <small>{row.company_name}</small>}</td>
                    <td className="nq-changes-summary">{summary(row, lang)}</td>
                    <td><button type="button" className="refresh nq-changes-toggle" aria-expanded={shown} aria-label={shown ? t('Hide details', 'إخفاء التفاصيل') : t('Show details', 'عرض التفاصيل')} onClick={() => setOpen(shown ? null : row.id)}><ChevronDown size={15} aria-hidden="true" /></button></td>
                  </tr>
                  {shown && (
                    <tr className="nq-changes-detail">
                      <td colSpan={6}>
                        <table>
                          <thead><tr><th>{t('Field', 'الحقل')}</th><th>{t('Before', 'قبل')}</th><th>{t('After', 'بعد')}</th></tr></thead>
                          <tbody>
                            {fieldRows(row).map((field) => (
                              <tr key={field.field}><th scope="row">{fieldLabel(field.field)}</th><td dir="auto">{valueText(field.before, lang)}</td><td dir="auto">{valueText(field.after, lang)}</td></tr>
                            ))}
                          </tbody>
                        </table>
                      </td>
                    </tr>
                  )}
                </Fragment>
              );
            })}
          </tbody>
        </table>
        {!rows.length && !busy && !error && <p className="empty">{t('No changes match.', 'لا توجد تغييرات مطابقة.')}</p>}
      </div>
      {more && <button type="button" className="refresh nq-changes-more" disabled={busy} onClick={() => void load(rows.length)}>{t('Show older changes', 'عرض تغييرات أقدم')}</button>}
    </section>
  );
}
