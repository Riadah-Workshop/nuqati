import { useEffect, useMemo, useState } from 'react';
import { Eye, Undo2 } from 'lucide-react';
import RowMenu from './RowMenu';
import './messages-recognition.css';
import {
  BODY_MAX, CATEGORIES, TITLE_MAX, audienceSummary, categoryText, messagePayload, messageProblem, recipientCount,
  type AudienceInfo, type AudienceKind, type Lang, type MessageDraft,
} from './recognitionUi';

type Request = (path: string, options?: RequestInit) => Promise<any>;
type Props = { request: Request; lang: Lang; companyId: string };
type Audience = AudienceInfo & { without_app_account: number };

const BLANK: MessageDraft = { title: '', body: '', category: 'announcement', kind: 'all', sites: [], driverIds: [], meetingAt: '', expiresAt: '' };

export default function Messages({ request, lang, companyId }: Props) {
  const ar = lang === 'ar';
  const cid = companyId ? Number(companyId) : null;
  const query = cid ? `?company_id=${cid}` : '';
  const [info, setInfo] = useState<Audience | null>(null);
  const [items, setItems] = useState<any[]>([]);
  const [draft, setDraft] = useState<MessageDraft>(BLANK);
  const [search, setSearch] = useState('');
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState('');
  const [detail, setDetail] = useState<any | null>(null);
  const fail = (e: unknown) => setNote(e instanceof Error ? e.message : String(e));
  const when = (value: string | null) => (value ? new Date(value).toLocaleString(ar ? 'ar-SA' : 'en-GB') : '');

  async function reload() {
    setDetail(null);
    if (!cid) { setInfo(null); setItems([]); return; }
    try {
      const [audience, list] = await Promise.all([request('/api/v1/announcements/audience' + query), request('/api/v1/announcements' + query)]);
      setInfo(audience);
      setItems(list.items || []);
    } catch (e) { fail(e); }
  }
  useEffect(() => { setDraft(BLANK); setNote(''); void reload(); }, [cid]);

  const counted = info ? recipientCount(draft.kind, info, draft.sites, draft.driverIds) : 0;
  const count = Number.isFinite(counted) ? counted : 0;
  const problem = messageProblem(draft, count, lang);
  const change = (patch: Partial<MessageDraft>) => setDraft((old) => ({ ...old, ...patch }));
  const toggleSite = (name: string) => change({ sites: draft.sites.includes(name) ? draft.sites.filter((s) => s !== name) : [...draft.sites, name] });
  const toggleDriver = (id: number) => change({ driverIds: draft.driverIds.includes(id) ? draft.driverIds.filter((d) => d !== id) : [...draft.driverIds, id] });
  const shownDrivers = useMemo(() => {
    const needle = search.trim().toLowerCase();
    return (info ? info.drivers : []).filter((d) => !needle || d.name.toLowerCase().includes(needle) || d.site.toLowerCase().includes(needle)).slice(0, 500);
  }, [info, search]);

  async function send() {
    if (problem || busy) return;
    if (!window.confirm(ar ? `إرسال الرسالة إلى ${count} سائق؟` : `Send this message to ${count} driver(s)?`)) return;
    setBusy(true); setNote('');
    try {
      const sent = await request('/api/v1/announcements', { method: 'POST', body: JSON.stringify(messagePayload(draft, cid)) });
      setNote(ar ? `تم الإرسال إلى ${sent.recipients} سائق` : `Sent to ${sent.recipients} driver(s)`);
      setDraft(BLANK);
      await reload();
    } catch (e) { fail(e); } finally { setBusy(false); }
  }

  async function open(id: number) {
    try { setDetail(await request(`/api/v1/announcements/${id}`)); } catch (e) { fail(e); }
  }

  async function retract(id: number) {
    if (!window.confirm(ar ? 'سحب الرسالة؟ ستختفي من صندوق السائقين ويبقى السجل.' : 'Retract this message? It disappears from the drivers\' inbox; the record stays.')) return;
    try { await request(`/api/v1/announcements/${id}/retract`, { method: 'POST' }); await reload(); } catch (e) { fail(e); }
  }

  if (!cid) return <section className="panel nq-msg" dir={ar ? 'rtl' : 'ltr'}><p>{ar ? 'اختر الشركة أولاً' : 'Select a company first.'}</p></section>;

  const reach = info && Number.isFinite(info.reachable) ? info.reachable : null;
  const audienceLabel = (kind: AudienceKind) => kind === 'all' ? (ar ? 'كل السائقين' : 'All drivers') : kind === 'sites' ? (ar ? 'مواقع' : 'Sites') : (ar ? 'سائقون محددون' : 'Chosen drivers');
  return <section className="panel nq-msg" dir={ar ? 'rtl' : 'ltr'}>
    <div className="nq-msg-heading">
      <div><h3>{ar ? 'رسائل إلى السائقين' : 'Messages to drivers'}</h3>
        <p>{ar ? 'إعلان أو دعاية أو دعوة اجتماع، نص عادي فقط.' : 'An announcement, advertising or a meeting notice, plain text only.'}</p></div>
      {reach !== null && <span className="nq-msg-badge">{ar ? `${reach} سائق يمكنه الاستلام` : `${reach} driver(s) can receive`}</span>}
    </div>
    {info && info.without_app_account > 0 && <p className="nq-msg-hint">{ar ? `${info.without_app_account} سائق نشط بلا حساب تطبيق ولن يصله شيء.` : `${info.without_app_account} active driver(s) have no app account and cannot receive messages.`}</p>}

    <div className="nq-msg-grid">
      <div className="nq-msg-compose">
        <h4>{ar ? 'رسالة جديدة' : 'New message'}</h4>
        <div className="nq-msg-form">
          <label>{ar ? 'النوع' : 'Category'}
            <select value={draft.category} onChange={(e) => change({ category: e.target.value })}>
              {CATEGORIES.map((c) => <option key={c} value={c}>{categoryText(c, lang)}</option>)}
            </select></label>
          <label className="nq-msg-title">{ar ? 'العنوان' : 'Title'}
            <input value={draft.title} maxLength={TITLE_MAX} onChange={(e) => change({ title: e.target.value })} dir="auto" /></label>
          <label className="nq-msg-wide">{ar ? 'الرسالة' : 'Message'}
            <textarea rows={4} value={draft.body} maxLength={BODY_MAX} onChange={(e) => change({ body: e.target.value })} dir="auto" />
            <small>{draft.body.length} / {BODY_MAX}</small></label>
          <label>{ar ? 'وقت الاجتماع (اختياري)' : 'Meeting time (optional)'}
            <input type="datetime-local" value={draft.meetingAt} onChange={(e) => change({ meetingAt: e.target.value })} /></label>
          <label>{ar ? 'تنتهي صلاحية الرسالة (اختياري)' : 'Message expires (optional)'}
            <input type="datetime-local" value={draft.expiresAt} onChange={(e) => change({ expiresAt: e.target.value })} /></label>
        </div>

        <div className="nq-msg-audience" role="group" aria-label={ar ? 'المستلمون' : 'Who receives it'}>
          <span className="nq-msg-label">{ar ? 'المستلمون' : 'Who receives it'}</span>
          <div className="nq-msg-segments">
            {(['all', 'sites', 'drivers'] as AudienceKind[]).map((kind) => <button key={kind} type="button" aria-pressed={draft.kind === kind}
              className={draft.kind === kind ? 'is-on' : ''} onClick={() => change({ kind })}>{audienceLabel(kind)}</button>)}
          </div>
          {draft.kind === 'sites' && info && <div className="nq-msg-choices">
            {info.sites.length === 0 && <p>{ar ? 'لا توجد مواقع مسجلة للسائقين' : 'No sites are recorded for the drivers.'}</p>}
            {info.sites.map((s) => <label key={s.name}><input type="checkbox" checked={draft.sites.includes(s.name)} onChange={() => toggleSite(s.name)} />{s.name} <small>({s.drivers})</small></label>)}
          </div>}
          {draft.kind === 'drivers' && info && <div>
            <input className="nq-msg-search" value={search} placeholder={ar ? 'بحث بالاسم أو الموقع' : 'Search by name or site'} onChange={(e) => setSearch(e.target.value)} />
            <div className="nq-msg-choices">
              {shownDrivers.map((d) => <label key={d.id}><input type="checkbox" checked={draft.driverIds.includes(d.id)} onChange={() => toggleDriver(d.id)} />{d.name}{d.site ? <small> · {d.site}</small> : null}</label>)}
              {shownDrivers.length === 0 && <p>{ar ? 'لا نتائج' : 'No match'}</p>}
            </div>
          </div>}
        </div>

        <div className="nq-msg-actions">
          <button type="button" className="primary" disabled={!!problem || busy} onClick={send}>
            {busy ? (ar ? 'جارٍ الإرسال…' : 'Sending…') : ar ? `إرسال إلى ${count} سائق` : `Send to ${count} driver(s)`}
          </button>
          {problem && (draft.title || draft.body) && <span className="nq-msg-hint" role="status">{problem}</span>}
        </div>
        {note && <div className="notice" role="status">{note}</div>}
      </div>

      <div className="nq-msg-sent">
        <h4>{ar ? 'الرسائل المرسلة' : 'Sent messages'} <small>{items.length}</small></h4>
        <ul className="nq-msg-list">
          {items.map((m) => <li key={m.id} className={m.retracted_at ? 'is-retracted' : ''}>
            <div className="nq-msg-item">
              <button type="button" className="nq-msg-open" onClick={() => { void open(m.id); }}>
                <strong dir="auto">{m.title}</strong>
                <span>{categoryText(m.category, lang)} · {when(m.created_at)}</span>
                <span>{audienceSummary(m.audience_kind, m.audience, lang)}</span>
              </button>
              <RowMenu lang={lang} label={ar ? 'إجراءات الرسالة' : 'Message actions'} items={[
                { id: 'view', label: ar ? 'عرض التفاصيل' : 'View details', icon: <Eye size={15} />, onSelect: () => { void open(m.id); } },
                { id: 'retract', label: ar ? 'سحب الرسالة' : 'Retract', icon: <Undo2 size={15} />, danger: true, disabled: !!m.retracted_at, onSelect: () => { void retract(m.id); } },
              ]} />
            </div>
            <div className="nq-msg-stats">
              <span>{ar ? 'وصلت' : 'Delivered'} <b>{m.delivered} / {m.recipients}</b></span>
              <span>{ar ? 'قُرئت' : 'Read'} <b>{m.read_count} / {m.recipients}</b></span>
              <span className={m.retracted_at ? 'nq-msg-state is-off' : 'nq-msg-state'}>{m.retracted_at ? (ar ? 'مسحوبة' : 'Retracted') : (ar ? 'نشطة' : 'Active')}</span>
            </div>
          </li>)}
          {items.length === 0 && <li className="nq-msg-empty">{ar ? 'لم تُرسل رسائل بعد' : 'No messages sent yet'}</li>}
        </ul>
      </div>
    </div>

    {detail && <div className="nq-msg-detail">
      <div className="nq-msg-heading"><h4 dir="auto">{detail.title}</h4><button type="button" className="refresh" onClick={() => setDetail(null)}>{ar ? 'إغلاق' : 'Close'}</button></div>
      <p className="nq-msg-hint">{categoryText(detail.category, lang)} · {when(detail.created_at)}{detail.meeting_at ? ` · ${ar ? 'الاجتماع' : 'Meeting'}: ${when(detail.meeting_at)}` : ''}{detail.expires_at ? ` · ${ar ? 'تنتهي' : 'Expires'}: ${when(detail.expires_at)}` : ''}</p>
      <pre className="nq-msg-body" dir="auto">{detail.body}</pre>
      <div className="table-wrap"><table>
        <thead><tr><th>{ar ? 'السائق' : 'Driver'}</th><th>{ar ? 'الموقع' : 'Site'}</th><th>{ar ? 'وصلت' : 'Delivered'}</th><th>{ar ? 'قُرئت' : 'Read'}</th></tr></thead>
        <tbody>{(detail.recipients || []).map((r: any) => <tr key={r.driver_id}>
          <td>{r.name}</td><td>{r.site}</td><td>{r.delivered_at ? when(r.delivered_at) : '—'}</td><td>{r.read_at ? when(r.read_at) : '—'}</td>
        </tr>)}</tbody>
      </table></div>
    </div>}
  </section>;
}
